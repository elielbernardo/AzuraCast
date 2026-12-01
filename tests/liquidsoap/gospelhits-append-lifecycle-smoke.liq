# Isolated Liquidsoap 2.4.6 append lifecycle stress test.
# This keeps the source graph small so clock.leak_warning remains meaningful.
settings.request.leak_warning := 1000

def gh_source(s) =
  let {audio=gh_audio, metadata=gh_metadata, track_marks=gh_track_marks} = source.tracks(s)
  source({audio=gh_audio, metadata=gh_metadata, track_marks=gh_track_marks})
end

gh_append_noop = source.fail()

gh_append_lifecycle_stress = append(
  id="gh_append_lifecycle_stress",
  merge=false,
  gh_source(
    playlist(
      id="gh_append_lifecycle_stress_playlist",
    mime_type="audio/x-mpegurl",
    mode="normal",
    loop=false,
    reload_mode="watch",
      "/var/azuracast/stations/gospelhits/playlists/gh_source_fail_stress.m3u"
    )
  ),
  fun (_) -> gh_append_noop
)

gh_append_lifecycle_count = ref(0)

def gh_append_lifecycle_track_seen(metadata) =
  gh_append_lifecycle_count := gh_append_lifecycle_count() + 1
  if gh_append_lifecycle_count() == 500 then
    log("GOSPEL HITS: isolated shared no-append lifecycle passed: 500 callbacks.")
    shutdown()
  end
end

gh_append_lifecycle_stress.on_track(synchronous=true, gh_append_lifecycle_track_seen)

output.dummy(
  id="gh_append_lifecycle_smoke_output",
  fallible=true,
  gh_append_lifecycle_stress
)
