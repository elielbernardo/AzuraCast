# Runtime smoke test for the same request.dynamic -> buffer -> cross pipeline
# used by the Gospel Hits AutoDJ rotation. The CI job provides a short WAV file.
def next_gospel_hits_smoke_request() =
  request.create("/tmp/gh-buffer-smoke.wav")
end

autodj_dynamic_smoke = request.dynamic(
  id="gh_smoke_autodj_dynamic",
  retry_delay=0.1,
  timeout=5.0,
  next_gospel_hits_smoke_request
)

autodj_buffered_smoke = buffer(
  id="gh_smoke_autodj_buffer",
  buffer=2.0,
  max=10.0,
  replay_metadata=true,
  autodj_dynamic_smoke
)

def gospel_hits_smoke_transition(old, new) =
  cross.simple(
    old.source,
    new.source,
    fade_in=1.5,
    fade_out=1.5
  )
end

crossfaded_smoke = cross(
  duration=1.5,
  gospel_hits_smoke_transition,
  autodj_buffered_smoke
)

log("GOSPEL_HITS_BUFFER_CROSSFADE_SMOKE_STARTED")
output.dummy(
  id="gh_smoke_dummy_output",
  fallible=true,
  register_telnet=false,
  crossfaded_smoke
)
