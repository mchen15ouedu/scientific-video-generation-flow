# Shorts are rendered from Segments, not cropped from the Master

Each Short is built from one or two Segments of the Timed Script and rendered natively in 9:16. It reuses the same Shots and Narration as the Master, and adds its own spoken Hook and burned-in captions. We rejected center-cropping or auto-reframing the finished 16:9 Master (the OpusClip-style approach). Charts, maps and on-screen text don't survive a crop, and since we already hold every source asset, a native vertical layout costs only render time.

## Consequences

Every graphic and Shot layout must exist in both 16:9 and 9:16, not just 16:9.
