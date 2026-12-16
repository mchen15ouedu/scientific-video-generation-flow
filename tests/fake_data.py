"""Fakes of the keyless data services graphics are built from, answering through the fake web
(tests/fake_web.py) in the shapes the real APIs sent when checked on 2026-12-01.

- USGS Water Data (api.waterdata.usgs.gov, OGC API v1): daily values, unsorted, values as text,
  paged by a `next` link; monitoring locations.
- USGS Watershed Boundary Dataset (hydro.nationalmap.gov ArcGIS REST, f=geojson).
- NOAA CO-OPS monthly means (api.tidesandcurrents.noaa.gov).
- NOAA NCEI Climate at a Glance, global annual temperature departures (www.ncei.noaa.gov).
- NASA POWER daily point data (power.larc.nasa.gov).
"""

from __future__ import annotations

import math
import re
from datetime import date, timedelta
from urllib.parse import urlencode

from fake_web import FakeWeb, json_response

USGS = "api.waterdata.usgs.gov"
WBD = "hydro.nationalmap.gov"
COOPS = "api.tidesandcurrents.noaa.gov"
NCEI = "www.ncei.noaa.gov"
POWER = "power.larc.nasa.gov"

# A wiggly, clearly non-rectangular outline around Vicksburg (lon, lat), and a larger region around it.
BASIN_RING = [(-90.83, 32.37), (-90.99, 32.24), (-91.17, 32.20), (-91.21, 31.94), (-91.42, 31.66),
              (-91.59, 31.41), (-91.66, 31.24), (-91.56, 31.00), (-91.51, 31.08), (-91.43, 31.45),
              (-91.23, 31.63), (-91.03, 32.10), (-90.81, 32.25), (-90.83, 32.37)]
REGION_RING = [(-90.2, 33.6), (-91.3, 33.4), (-92.4, 32.6), (-92.1, 31.4), (-91.8, 30.6), (-90.9, 30.9),
               (-90.5, 31.8), (-90.2, 33.6)]
SITES = {"07289000": ("MISSISSIPPI RIVER AT VICKSBURG, MS", -90.9058333333333, 32.315)}


def daily_flow(day: date) -> float:
    """A made-up seasonal flow, highest in spring, with a big 2019 flood."""
    season = 400_000 + 250_000 * math.cos(2 * math.pi * (day.timetuple().tm_yday - 100) / 365)
    return round(season * (1.6 if day.year == 2019 else 1.0) + (day.day % 7) * 1_000)


class FakeDataServices:
    def __init__(self, web: FakeWeb):
        self.web = web
        self.provisional_from: date | None = None  # daily values from this day on are Provisional
        self.page_size: int | None = None  # serve daily values in pages of this many, linked by `next`
        self.down: set[str] = set()  # hosts that answer 500
        self.coops_missing: set[str] = set()  # tide-gauge months (YYYY-MM) or whole years (YYYY) with no value
        web.route(USGS, "/ogcapi/v1/collections/daily/items", self._daily)
        web.route(USGS, "/ogcapi/v1/collections/monitoring-locations/items/", self._site)
        web.route(WBD, "/arcgis/rest/services/wbd/MapServer/", self._wbd)
        web.route(COOPS, "/api/prod/datagetter", self._coops)
        web.route(NCEI, "/access/monitoring/climate-at-a-glance/global/time-series/globe/tavg/land_ocean/", self._cag)
        web.route(POWER, "/api/temporal/daily/point", self._power)

    def requests_to(self, host: str) -> list:
        return [sent for sent in self.web.sent if sent.host == host]

    def _broken(self, sent):
        return json_response({"error": "unavailable"}, status=500) if sent.host in self.down else None

    def _daily(self, sent):
        if broken := self._broken(sent):
            return broken
        params = sent.params
        first, last = (date.fromisoformat(part) for part in params["time"].split("/"))
        site = params["monitoring_location_id"]
        rows = []
        day = first
        while day <= last:
            status = "Provisional" if self.provisional_from and day >= self.provisional_from else "Approved"
            rows.append({"type": "Feature", "id": f"{site}-{day}", "geometry": None,
                         "properties": {"time": day.isoformat(), "value": str(daily_flow(day)),
                                        "unit_of_measure": "ft^3/s", "approval_status": status}})
            day += timedelta(days=1)
        rows.sort(key=lambda row: (sum(map(ord, row["id"])) * 7919) % 1009)  # the API does not sort by time
        offset = int(params.get("cursor", "0"))
        size = self.page_size or int(params.get("limit", "10"))
        page = rows[offset:offset + size]
        links = []
        if offset + size < len(rows):
            following = {**params, "cursor": str(offset + size)}
            links.append({"rel": "next", "href": f"https://{USGS}{sent.path}?{urlencode(following)}"})
        return json_response({"type": "FeatureCollection", "features": page, "numberReturned": len(page),
                              "links": links})

    def _site(self, sent):
        if broken := self._broken(sent):
            return broken
        site = sent.path.rsplit("/", 1)[1].removeprefix("USGS-")
        if site not in SITES:
            return json_response({"code": "NotFound", "description": "item not found"}, status=404)
        name, lon, lat = SITES[site]
        return json_response({"type": "Feature", "id": f"USGS-{site}", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                              "properties": {"id": f"USGS-{site}", "monitoring_location_name": name,
                                             "hydrologic_unit_code": "08060100", "drainage_area": 1144500.0}})

    def _wbd(self, sent):
        if broken := self._broken(sent):
            return broken
        layer = int(sent.path.split("/MapServer/")[1].split("/")[0])
        digits = {1: 2, 2: 4, 3: 6, 4: 8, 5: 10, 6: 12}[layer]
        if like := re.fullmatch(r"UPPER\(name\) LIKE '%(.+)%'", sent.params["where"]):
            units = {4: ("0806", "Lower Mississippi-Big Black", 33_000.0), 8: ("08060100", "Lower Mississippi-Natchez", 1793.03)}
            hits = [] if digits not in units or like.group(1) not in units[digits][1].upper() else [units[digits]]
            return json_response({"features": [{"attributes": {"name": name, f"huc{digits}": code, "areasqkm": area}}
                                               for code, name, area in hits]})
        match = re.fullmatch(rf"huc{digits}\s*=\s*'(\d{{{digits}}})'", sent.params["where"])
        if not match:
            return json_response({"error": {"code": 400, "message": "Invalid query"}}, status=400)
        code = match.group(1)
        if not ("08060100".startswith(code) or code == "08060100"):
            return json_response({"type": "FeatureCollection", "features": []})
        ring = BASIN_RING if digits >= 8 else REGION_RING
        name = "Lower Mississippi-Natchez" if digits >= 8 else "Lower Mississippi-Big Black"
        return json_response({"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in ring]]},
             "properties": {"name": name, f"huc{digits}": code, "areasqkm": 1793.03}}]})

    def _coops(self, sent):
        if broken := self._broken(sent):
            return broken
        params = sent.params
        first, last = int(params["begin_date"][:4]), int(params["end_date"][:4])
        rows = [{"year": str(year), "month": str(month), "MSL": f"{0.002 * (year - 2000) + 0.01 * month:.3f}",
                 "MHHW": "0.8", "inferred": "0"}
                for year in range(first, last + 1) for month in range(1, 13)
                if not {str(year), f"{year}-{month:02d}"} & self.coops_missing]
        return json_response({"metadata": {"id": params["station"], "name": "The Battery", "lat": "40.7006",
                                           "lon": "-74.0142"}, "data": rows})

    def _cag(self, sent):
        if broken := self._broken(sent):
            return broken
        first, last = map(int, sent.path.split("/")[-2].split("-"))
        return json_response({"description": {"title": "Global Land and Ocean January - December Average Temperature Departures",
                                              "units": "Degrees Celsius", "base_period": "1901-2000"},
                              "data": {str(year): {"departure": round(-0.2 + 0.01 * (year - 1850), 2)}
                                       for year in range(first, last + 1)}})

    def _power(self, sent):
        if broken := self._broken(sent):
            return broken
        params = sent.params
        first, last = date(*_ymd(params["start"])), date(*_ymd(params["end"]))
        values, day = {}, first
        while day <= last:
            values[day.strftime("%Y%m%d")] = -999.0 if day.day == 13 else round(2 + (day.day % 5) * 1.5, 2)
            day += timedelta(days=1)
        name = params["parameters"]
        return json_response({"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0, 0]},
                              "properties": {"parameter": {name: values}},
                              "header": {"title": "NASA/POWER Source Native Resolution Daily Data", "sources": ["MERRA2"],
                                         "fill_value": -999.0},
                              "parameters": {name: {"units": "mm/day", "longname": "Precipitation Corrected"}}})


def _ymd(text: str) -> tuple[int, int, int]:
    return int(text[:4]), int(text[4:6]), int(text[6:8])
