"""The keyless data services charts and maps are built from, each behind `web.get`.

Every provider was checked with live, keyless requests on 2026-12-01 (see
<data>/notes/open-data.md). None needs an account, a key, a name or an email.

- Series, for charts: `usgs-daily` (USGS Water Data daily values at a monitoring
  location), `noaa-coops` (NOAA tide-gauge monthly means), `ncei-cag` (NOAA NCEI
  global annual temperature departures), `nasa-power` (NASA POWER daily point
  estimates).
- Shapes and points, for maps: `usgs-wbd` (a basin's outline from the USGS Watershed
  Boundary Dataset, by its HUC) and `usgs-site` (a USGS monitoring location).

A request is a dict naming its `provider` and that provider's fields (`PROVIDERS`
lists them). `request_problems` lists everything wrong with one before anything is
fetched. `fetch_series`, `fetch_basin` and `fetch_site` return a `Fetched`: the
data, what was asked (URL and parameters), when, and the raw responses, which the
Graphics stage keeps beside the graphic.

Each provider belongs to an agency (`agency_hosts`): a Source whose link is on one of
those hosts is that agency's. A graphic is tied to its Source more tightly still: the
Source must name the very dataset a request fetches (`names_dataset`), by the request's
site, station or HUC, or by the dataset's own name when it has no such ID.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlencode, urlsplit

from media_pipeline import web
from media_pipeline.clock import now
from media_pipeline.errors import PipelineError

USGS_HOSTS = ("usgs.gov", "nationalmap.gov", "sciencebase.gov")
NOAA_HOSTS = ("noaa.gov",)
NASA_HOSTS = ("nasa.gov",)

USGS_DAILY = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/daily/items"
USGS_SITE = "https://api.waterdata.usgs.gov/ogcapi/v1/collections/monitoring-locations/items/USGS-{site}"
WBD = "https://hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer/{layer}/query"
COOPS = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
CAG = ("https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/global/time-series/globe/tavg/"
       "land_ocean/12/12/{start}-{end}/data.json")
POWER = "https://power.larc.nasa.gov/api/temporal/daily/point"

APPLICATION = "media_pipeline"  # CO-OPS asks for an application name: the software's, never a person's
USGS_PAGE = 10_000  # daily values per page
MAX_PAGES = 20
MAX_YEARS = {"usgs-daily": 60, "noaa-coops": 200, "ncei-cag": 200, "nasa-power": 20}
WBD_LAYERS = {2: 1, 4: 2, 6: 3, 8: 4, 10: 5, 12: 6}  # HUC digits -> layer of the WBD map service
WBD_OFFSET = {2: 0.01, 4: 0.005, 6: 0.002, 8: 0.001, 10: 0.0005, 12: 0.0002}  # degrees the server may simplify by
COOPS_FIELDS = ("MSL", "MTL", "MHHW", "MHW", "MLW", "MLLW", "highest", "lowest")
COOPS_DATUMS = ("MSL", "MLLW", "MHHW", "NAVD", "STND")
# A station's or site's number as a Source writes it: "station 8518750", "site no. 07289000",
# ".../monitoring-location/USGS-07289000/", "stationhome.html?id=8518750".
NAMED_NUMBER = re.compile(
    r"(?:\b(?:station|site|gauge|gage|monitoring[ -]location)s?\b\W{0,3}(?:(?:id|no|number)\b\W{0,3})?|[?&]id=)"
    r"(?:USGS-)?(\d+)(?!\d)",
    re.IGNORECASE,
)
POWER_PARAMETERS = ("PRECTOTCORR", "T2M", "T2M_MAX", "T2M_MIN", "RH2M", "WS2M", "ALLSKY_SFC_SW_DWN")


@dataclass(frozen=True)
class Provider:
    agency: str
    hosts: tuple[str, ...]
    gives: str  # "series" (charts), "shape" or "point" (maps)
    fields: dict[str, str]  # field -> what it holds; `provider` is implied
    optional: tuple[str, ...] = ()
    what: str = ""
    step: str = ""  # a series' time step: "day", "month" or "year"
    named_by: str = ""  # the request field whose value a Source's citation or link must carry
    titles: tuple[str, ...] = ()  # or the names that mark a Source as this dataset; the first is shown
    id_shape: str = ""  # for a series, the regex `named_by`'s value matches, to spot it in a Source (`datasets_named`)


PROVIDERS = {
    "usgs-daily": Provider(
        "U.S. Geological Survey", USGS_HOSTS, "series",
        {"site": "USGS monitoring location number, such as 07289000",
         "parameter": "USGS parameter code: 00060 discharge (default), 00065 gage height, 00010 water temperature",
         "statistic": "USGS statistic code: 00003 daily mean (default), 00001 daily max, 00002 daily min",
         "start": "first day, YYYY-MM-DD", "end": "last day, YYYY-MM-DD"},
        optional=("parameter", "statistic"),
        what="Daily values at a USGS monitoring location (USGS Water Data APIs).",
        step="day",
        named_by="site",
        id_shape=r"\d{8,15}",
    ),
    "noaa-coops": Provider(
        "NOAA", NOAA_HOSTS, "series",
        {"station": "NOAA tide station ID, such as 8518750",
         "field": f"monthly value: {', '.join(COOPS_FIELDS)} (default MSL, mean sea level)",
         "datum": f"vertical datum: {', '.join(COOPS_DATUMS)} (default MSL)",
         "start": "first year, YYYY", "end": "last year, YYYY"},
        optional=("field", "datum"),
        what="Monthly mean water levels at a NOAA tide gauge (CO-OPS), in metres.",
        step="month",
        named_by="station",
        id_shape=r"\d{7}",
    ),
    "ncei-cag": Provider(
        "NOAA", NOAA_HOSTS, "series",
        {"start": "first year, YYYY (from 1850)", "end": "last year, YYYY"},
        what="Global land and ocean annual temperature departure from the 1901-2000 average (NOAA NCEI "
             "Climate at a Glance), in degrees Celsius.",
        step="year",
        titles=("Climate at a Glance", "climate-at-a-glance"),
    ),
    "nasa-power": Provider(
        "NASA", NASA_HOSTS, "series",
        {"latitude": "decimal degrees", "longitude": "decimal degrees",
         "parameter": f"one of {', '.join(POWER_PARAMETERS)} (PRECTOTCORR: precipitation, T2M: air temperature)",
         "start": "first day, YYYY-MM-DD (from 1981)", "end": "last day, YYYY-MM-DD"},
        what="Daily values at a point from NASA POWER: gridded model estimates, not station measurements.",
        step="day",
        titles=("NASA POWER", "power.larc.nasa.gov", "POWER Project", "Prediction Of Worldwide Energy Resources"),
    ),
    "usgs-wbd": Provider(
        "U.S. Geological Survey", USGS_HOSTS, "shape",
        {"huc": "hydrologic unit code of 2, 4, 6, 8, 10 or 12 digits"},
        what="A basin's outline from the USGS Watershed Boundary Dataset.",
        named_by="huc",
        titles=("Watershed Boundary Dataset", "watershed-boundary-dataset", "WBD"),
    ),
    "usgs-site": Provider(
        "U.S. Geological Survey", USGS_HOSTS, "point",
        {"site": "USGS monitoring location number, such as 07289000"},
        what="Where a USGS monitoring location is, and its name.",
        named_by="site",
    ),
}
SERIES_PROVIDERS = tuple(name for name, provider in PROVIDERS.items() if provider.gives == "series")


@dataclass
class Series:
    points: list[tuple[str, float]]  # (time, value): YYYY-MM-DD, YYYY-MM or YYYY, oldest first
    unit: str
    step: str  # "day", "month" or "year"
    notes: list[str] = field(default_factory=list)  # what the graphic must say about the data


@dataclass
class Basin:
    huc: str
    name: str
    rings: list[list[tuple[float, float]]]  # (lon, lat); outer rings and holes alike
    area_km2: float | None


@dataclass
class Site:
    site: str
    name: str
    lon: float
    lat: float


@dataclass
class Fetched:
    provider: str
    data: Series | Basin | Site
    url: str  # the first request, with its parameters
    requests: int
    retrieved: str
    raw: list[bytes]

    def record(self) -> dict:
        """What the Graphics record keeps about this fetch."""
        found = {"provider": self.provider, "url": self.url, "requests": self.requests, "retrieved": self.retrieved}
        if isinstance(self.data, Series):
            points = self.data.points
            found.update(values=len(points), first=points[0][0], last=points[-1][0], unit=self.data.unit,
                         notes=list(self.data.notes))
        elif isinstance(self.data, Basin):
            found.update(huc=self.data.huc, name=self.data.name, area_km2=self.data.area_km2)
        else:
            found.update(site=self.data.site, name=self.data.name, lon=self.data.lon, lat=self.data.lat)
        return found


def describe() -> dict:
    """The providers as `graphics plan` prints them for Claude."""
    return {
        name: {"agency": p.agency, "gives": p.gives, "what": p.what, "fields": p.fields,
               "optional": list(p.optional), "source_link_hosts": list(p.hosts),
               "source_names": _how_named(p)}
        for name, p in PROVIDERS.items()
    }


def _how_named(provider: Provider) -> str:
    ways = [f"its {provider.named_by}"] if provider.named_by else []
    ways += [f'"{provider.titles[0]}"'] if provider.titles else []
    return f"the Source's citation or link carries {' or '.join(ways)}"


def agency_hosts(provider: str) -> tuple[str, ...]:
    return PROVIDERS[provider].hosts


def link_is_agencys(link: str | None, provider: str) -> bool:
    """Whether a Source's link is on one of the provider's agency hosts (or under one)."""
    host = (urlsplit(link or "").hostname or "").lower()
    return any(host == known or host.endswith("." + known) for known in PROVIDERS[provider].hosts)


def names_dataset(source: dict, provider: str, request: dict) -> bool:
    """Whether a Source names the dataset a request fetches: its citation or link carries the
    request's site, station or HUC as a whole number, or one of the dataset's own names."""
    known = PROVIDERS[provider]
    text = f"{source.get('citation') or ''} {source.get('link') or ''}".lower()
    value = str(request.get(known.named_by) or "") if known.named_by else ""
    if value and re.search(rf"(?<!\d){re.escape(value)}(?!\d)", text):
        return True
    return any(re.search(rf"(?<![a-z0-9]){re.escape(title.lower())}(?![a-z0-9])", text) for title in known.titles)


def datasets_named(source: dict) -> list[dict]:
    """The series a Source names, each as the part of a request that names it: a station or site
    number after a word such as "station" or "site" (or "id=" in its link), in the provider's ID
    shape, as {"provider": "noaa-coops", "station": "8518750"}; or a dataset's own name, as
    {"provider": "ncei-cag"}. Only a Source linked to the provider's agency counts, so an NCEI
    accession number or another agency's station is never taken for one."""
    text = f"{source.get('citation') or ''} {source.get('link') or ''}"
    numbers = list(dict.fromkeys(match.group(1) for match in NAMED_NUMBER.finditer(text)))
    found = []
    for name in SERIES_PROVIDERS:
        known = PROVIDERS[name]
        if not link_is_agencys(source.get("link"), name):
            continue
        if known.named_by:
            found += [{"provider": name, known.named_by: number} for number in numbers
                      if re.fullmatch(known.id_shape, number)]
        elif names_dataset(source, name, {}):
            found.append({"provider": name})
    return found


def dataset_name(provider: str, request: dict) -> str:
    """How a refusal names the dataset a request fetches: "site 07289000", "Climate at a Glance"."""
    known = PROVIDERS[provider]
    return f"{known.named_by} {request[known.named_by]}" if known.named_by else known.titles[0]


# Checking a request before anything is fetched.


def request_problems(request, where: str) -> list[str]:
    """Everything wrong with a series request (a chart's `data`)."""
    if not isinstance(request, dict):
        return [f"{where}: 'data' must be a JSON object naming its provider."]
    name = request.get("provider")
    if name not in SERIES_PROVIDERS:
        return [f"{where}: provider {name!r} is not one of {', '.join(SERIES_PROVIDERS)}."]
    provider = PROVIDERS[name]
    found = []
    allowed = {"provider", *provider.fields}
    found += [f"{where}: {name} has no field {key!r} (fields: {', '.join(provider.fields)})."
              for key in sorted(set(request) - allowed)]
    found += [f"{where}: {name} needs {key!r} ({provider.fields[key]})."
              for key in provider.fields if key not in request and key not in provider.optional]
    if found:
        return found
    return found + _value_problems(name, request, where)


def huc_problems(huc, where: str) -> list[str]:
    if not (isinstance(huc, str) and re.fullmatch(r"\d+", huc) and len(huc) in WBD_LAYERS):
        return [f"{where}: huc {huc!r} must be a hydrologic unit code of 2, 4, 6, 8, 10 or 12 digits, as text."]
    return []


def site_problems(site, where: str) -> list[str]:
    if not (isinstance(site, str) and re.fullmatch(r"\d{8,15}", site)):
        return [f"{where}: site {site!r} must be a USGS monitoring location number of 8 to 15 digits, as text."]
    return []


def _value_problems(name: str, request: dict, where: str) -> list[str]:
    found = []
    text = {key: value for key, value in request.items() if key != "provider"}
    for key, value in text.items():
        if key not in ("latitude", "longitude") and not isinstance(value, str):
            found.append(f"{where}: {key} must be text, such as \"{_example(name, key)}\".")
    if found:
        return found
    if name == "usgs-daily":
        found += site_problems(request["site"], where)
        for key in ("parameter", "statistic"):
            if key in request and not re.fullmatch(r"\d{5}", request[key]):
                found.append(f"{where}: {key} {request[key]!r} must be a 5-digit USGS code.")
    if name == "noaa-coops":
        if not re.fullmatch(r"\d{7}", request["station"]):
            found.append(f"{where}: station {request['station']!r} must be a 7-digit NOAA station ID.")
        if request.get("field", "MSL") not in COOPS_FIELDS:
            found.append(f"{where}: field {request['field']!r} must be one of {', '.join(COOPS_FIELDS)}.")
        if request.get("datum", "MSL") not in COOPS_DATUMS:
            found.append(f"{where}: datum {request['datum']!r} must be one of {', '.join(COOPS_DATUMS)}.")
    if name == "nasa-power":
        for key, limit in (("latitude", 90), ("longitude", 180)):
            value = request[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not -limit <= value <= limit:
                found.append(f"{where}: {key} must be a number from {-limit} to {limit}.")
        if request["parameter"] not in POWER_PARAMETERS:
            found.append(f"{where}: parameter {request['parameter']!r} must be one of {', '.join(POWER_PARAMETERS)}.")
    found += _range_problems(name, request, where)
    return found


def _range_problems(name: str, request: dict, where: str) -> list[str]:
    yearly = name in ("noaa-coops", "ncei-cag")
    try:
        if yearly:
            if not all(re.fullmatch(r"\d{4}", request[key]) for key in ("start", "end")):
                raise ValueError
            first, last = int(request["start"]), int(request["end"])
        else:
            first_day, last_day = date.fromisoformat(request["start"]), date.fromisoformat(request["end"])
            if not all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", request[key]) for key in ("start", "end")):
                raise ValueError
            first, last = first_day.year, last_day.year
            if last_day < first_day:
                return [f"{where}: end {request['end']} is before start {request['start']}."]
    except ValueError:
        shape = "YYYY" if yearly else "YYYY-MM-DD"
        return [f"{where}: start and end must be {shape}."]
    if last < first:
        return [f"{where}: end {request['end']} is before start {request['start']}."]
    if last - first + 1 > MAX_YEARS[name]:
        return [f"{where}: {name} serves at most {MAX_YEARS[name]} years at once; this asks for {last - first + 1}."]
    if name == "ncei-cag" and first < 1850:
        return [f"{where}: ncei-cag starts in 1850."]
    if name == "nasa-power" and first < 1981:
        return [f"{where}: nasa-power starts in 1981."]
    return []


def _example(name: str, key: str) -> str:
    return {"site": "07289000", "station": "8518750", "start": "2015-01-01", "end": "2024-12-31",
            "parameter": "00060", "statistic": "00003", "field": "MSL", "datum": "MSL"}.get(key, "...")


# Fetching.


def fetch_series(request: dict) -> Fetched:
    """The series a checked request asks for, oldest first."""
    name = request["provider"]
    return {"usgs-daily": _usgs_daily, "noaa-coops": _coops, "ncei-cag": _cag, "nasa-power": _power}[name](request)


def _usgs_daily(request: dict) -> Fetched:
    params = {
        "monitoring_location_id": f"USGS-{request['site']}",
        "parameter_code": request.get("parameter", "00060"),
        "statistic_id": request.get("statistic", "00003"),
        "time": f"{request['start']}/{request['end']}",
        "f": "json",
        "limit": str(USGS_PAGE),
        "properties": "time,value,unit_of_measure,approval_status",
        "skipGeometry": "true",
    }
    first = _url(USGS_DAILY, params)
    url, raw, rows = first, [], []
    for _ in range(MAX_PAGES):
        body, reply = _get_json(url, "USGS Water Data")
        raw.append(body)
        rows += reply.get("features") or []
        url = next((link["href"] for link in reply.get("links", []) if link.get("rel") == "next"), None)
        if url is None:
            break
    else:
        raise PipelineError(f"USGS Water Data sent more than {MAX_PAGES} pages for {first}; ask for fewer years.")
    points, units, provisional = {}, set(), False
    for row in rows:
        values = row.get("properties") or {}
        if values.get("value") in (None, ""):
            continue
        points[values["time"][:10]] = float(values["value"])
        units.add(values.get("unit_of_measure") or "")
        provisional = provisional or values.get("approval_status") != "Approved"
    if not points:
        raise PipelineError(
            f"USGS Water Data has no daily values for site {request['site']}, parameter "
            f"{params['parameter_code']}, {request['start']} to {request['end']}."
        )
    notes = ["Includes provisional data, subject to revision."] if provisional else []
    unit = _unit(sorted(units - {""})[0]) if units - {""} else ""
    return Fetched("usgs-daily", Series(sorted(points.items()), unit, "day", notes), first, len(raw), now(), raw)


def _coops(request: dict) -> Fetched:
    params = {
        "product": "monthly_mean", "station": request["station"], "begin_date": f"{request['start']}0101",
        "end_date": f"{request['end']}1231", "datum": request.get("datum", "MSL"), "units": "metric",
        "time_zone": "gmt", "format": "json", "application": APPLICATION,
    }
    url = _url(COOPS, params)
    body, reply = _get_json(url, "NOAA CO-OPS")
    if "error" in reply:
        raise PipelineError(f"NOAA CO-OPS refused station {request['station']}: {reply['error'].get('message', reply['error'])}")
    key = request.get("field", "MSL")
    points = [(f"{int(row['year']):04d}-{int(row['month']):02d}", float(row[key]))
              for row in reply.get("data", []) if str(row.get(key, "")).strip()]
    if not points:
        raise PipelineError(f"NOAA CO-OPS has no monthly {key} for station {request['station']} in those years.")
    notes = [f"Relative to the station's {params['datum']} datum."]
    return Fetched("noaa-coops", Series(sorted(points), "m", "month", notes), url, 1, now(), [body])


def _cag(request: dict) -> Fetched:
    url = CAG.format(start=request["start"], end=request["end"])
    body, reply = _get_json(url, "NOAA NCEI")
    points = [(year, float(value["departure"])) for year, value in (reply.get("data") or {}).items()
              if value.get("departure") is not None]
    if not points:
        raise PipelineError(f"NOAA NCEI sent no temperature departures for {request['start']} to {request['end']}.")
    base = (reply.get("description") or {}).get("base_period", "1901-2000")
    notes = [f"Difference from the {base} average."]
    return Fetched("ncei-cag", Series(sorted(points), "°C", "year", notes), url, 1, now(), [body])


def _power(request: dict) -> Fetched:
    name = request["parameter"]
    params = {
        "parameters": name, "community": "AG", "longitude": f"{request['longitude']:g}",
        "latitude": f"{request['latitude']:g}", "start": request["start"].replace("-", ""),
        "end": request["end"].replace("-", ""), "format": "JSON",
    }
    url = _url(POWER, params)
    body, reply = _get_json(url, "NASA POWER")
    fill = (reply.get("header") or {}).get("fill_value", -999.0)
    values = ((reply.get("properties") or {}).get("parameter") or {}).get(name) or {}
    points = [(f"{day[:4]}-{day[4:6]}-{day[6:8]}", float(value)) for day, value in values.items() if value != fill]
    if not points:
        raise PipelineError(f"NASA POWER sent no {name} values for that point and those days.")
    unit = _unit(((reply.get("parameters") or {}).get(name) or {}).get("units", ""))
    notes = ["Gridded model estimate, not a station measurement."]
    return Fetched("nasa-power", Series(sorted(points), unit, "day", notes), url, 1, now(), [body])


def fetch_basin(huc: str) -> Fetched:
    """A hydrologic unit's outline, as (lon, lat) rings."""
    digits = len(huc)
    params = {
        "where": f"huc{digits}='{huc}'", "outFields": f"name,huc{digits},areasqkm", "returnGeometry": "true",
        "outSR": "4326", "f": "geojson", "maxAllowableOffset": str(WBD_OFFSET[digits]), "geometryPrecision": "5",
    }
    url = _url(WBD.format(layer=WBD_LAYERS[digits]), params)
    body, reply = _get_json(url, "the USGS Watershed Boundary Dataset")
    features = reply.get("features") or []
    if not features:
        raise PipelineError(f"The USGS Watershed Boundary Dataset has no hydrologic unit {huc}.")
    rings: list[list[tuple[float, float]]] = []
    for feature in features:
        geometry = feature.get("geometry") or {}
        polygons = geometry.get("coordinates") or []
        if geometry.get("type") == "Polygon":
            polygons = [polygons]
        for polygon in polygons:
            rings += [[(float(x), float(y)) for x, y, *_ in ring] for ring in polygon]
    properties = features[0].get("properties") or {}
    area = properties.get("areasqkm")
    return Fetched("usgs-wbd", Basin(huc, properties.get("name") or f"HUC {huc}", rings,
                                     float(area) if area is not None else None), url, 1, now(), [body])


def find_basins(name: str, limit: int = 25) -> list[dict]:
    """Hydrologic units whose name holds `name` (any case), largest first, from regions (HUC2)
    down to subbasins (HUC8): {"huc", "name", "digits", "area_km2"} each, without outlines."""
    words = re.sub(r"[^A-Za-z0-9 .\-]", "", name).strip().upper()
    if not words:
        raise PipelineError("Give a basin name to look for, such as \"Illinois\".")
    found = []
    for digits in (2, 4, 6, 8):
        params = {"where": f"UPPER(name) LIKE '%{words}%'", "outFields": f"name,huc{digits},areasqkm",
                  "returnGeometry": "false", "f": "json"}
        _, reply = _get_json(_url(WBD.format(layer=WBD_LAYERS[digits]), params), "the USGS Watershed Boundary Dataset")
        for feature in reply.get("features") or []:
            values = feature.get("attributes") or {}
            found.append({"huc": values.get(f"huc{digits}"), "name": values.get("name"), "digits": digits,
                          "area_km2": values.get("areasqkm")})
    return found[:limit]


def site_basin(site: str) -> dict:
    """A USGS monitoring location, the hydrologic unit it sits in, and that unit's parents' codes."""
    url = _url(USGS_SITE.format(site=site), {"f": "json"})
    _, reply = _get_json(url, "USGS Water Data")
    values = reply.get("properties") or {}
    huc = values.get("hydrologic_unit_code") or ""
    return {"site": site, "name": values.get("monitoring_location_name"), "huc": huc,
            "within": [huc[:n] for n in (2, 4, 6, 8, 10) if len(huc) > n],
            "drainage_area_mi2": values.get("drainage_area")}


def fetch_site(site: str) -> Fetched:
    """A USGS monitoring location: its name and where it is."""
    url = _url(USGS_SITE.format(site=site), {"f": "json"})
    body, reply = _get_json(url, "USGS Water Data")
    lon, lat = (reply.get("geometry") or {}).get("coordinates", [None, None])[:2]
    if lon is None:
        raise PipelineError(f"USGS Water Data has no location for monitoring location {site}.")
    name = (reply.get("properties") or {}).get("monitoring_location_name") or f"USGS {site}"
    return Fetched("usgs-site", Site(site, name, float(lon), float(lat)), url, 1, now(), [body])


def _url(base: str, params: dict) -> str:
    return f"{base}?{urlencode(params)}"


def _get_json(url: str, service: str) -> tuple[bytes, dict]:
    """The reply's bytes and JSON object. An error names the service, never the request URL,
    which may carry a key (README convention 7)."""
    response = web.get(url)
    if response.status == 404:
        raise PipelineError(f"{service} has nothing for this request (404): check its station, site or dates.")
    if not response.ok:
        raise PipelineError(f"{service} answered {response.status}; it may be down. Try again later.")
    reply = response.json()
    if not isinstance(reply, dict):
        raise PipelineError(f"{service} sent a reply that is not a JSON object.")
    return response.body, reply


def _unit(text: str) -> str:
    return {"ft^3/s": "ft³/s", "ft3/s": "ft³/s", "m^3/s": "m³/s", "deg C": "°C", "C": "°C", "mm/day": "mm/day"}.get(
        text, text.replace("^3", "³").replace("^2", "²")
    )
