# Smoke test of the exact versioned Gospel Hits schedule.
# Native AzuraCast song playlists are request-based sources (playlist()).
# Use temporary local M3U files and the real AzuraCast jingle wrapper.
# The production bootstrap declares the azuracast namespace before utilities.liq.
let azuracast = ()
%include "/var/azuracast/liquidsoap/utilities.liq"

playlist_super_sequencia = playlist("/tmp/gh-smoke-empty.m3u")
playlist_classic_hits = playlist("/tmp/gh-runtime-playlists/classic-music.m3u")
playlist_gospel_beats = playlist("/tmp/gh-smoke-empty.m3u")
playlist_conexao_hits = playlist("/tmp/gh-smoke-empty.m3u")
playlist_hits_brasil = playlist("/tmp/gh-smoke-empty.m3u")
playlist_gospel_rock = playlist("/tmp/gh-smoke-empty.m3u")
playlist_pop_hits = playlist("/tmp/gh-smoke-empty.m3u")
playlist_ultimo_volume = playlist("/tmp/gh-smoke-empty.m3u")
playlist_gospel_club = playlist("/tmp/gh-smoke-empty.m3u")
# The general-rotation runtime fixture must behave like the live AutoDJ source:
# it is continuous, rather than a finite one-pass M3U. A finite fixture stops
# after its queue drains and cannot prove append() resumes after each bridge.
playlist_rotacao_geral = playlist.list(
  id="gh_advanced_rotation_fixture",
  mode="normal",
  loop=true,
  prefetch=5,
  [
    "/tmp/gh-runtime-playlists/general-song-1.wav",
    "/tmp/gh-runtime-playlists/general-song-2.wav",
    "/tmp/gh-runtime-playlists/general-song-3.wav",
    "/tmp/gh-runtime-playlists/general-song-4.wav",
    "/tmp/gh-runtime-playlists/general-song-5.wav",
    "/tmp/gh-runtime-playlists/general-song-6.wav",
    "/tmp/gh-runtime-playlists/general-song-7.wav"
  ]
)

# Top Hits native playlists and program jingles used by the custom schedule.
playlist_top_hits = playlist("/tmp/gh-smoke-empty.m3u")
playlist_abertura_top_hits = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_aviso___top_hits = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_break_top_hits = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_volta_de_broco_top_hits = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_encerramento_top_hits = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas_pontes_28rotacao_geral29 = azuracast.utilities.drop_metadata(playlist("/tmp/gh-runtime-playlists/general-bridge.m3u"))

# Preserve EXTINF titles in this test-only harness so runtime assertions can verify order.
playlist_compartilhado___comerciais___saida_de_bloco = playlist("/tmp/gh-runtime-playlists/entry-exit.m3u")
playlist_compartilhado___comerciais___anuncios = playlist("/tmp/gh-runtime-playlists/entry-ads.m3u")
playlist_compartilhado___comerciais___vhts_entre_comerciais = playlist("/tmp/gh-runtime-playlists/entry-vhts.m3u")
playlist_compartilhado___comerciais___volta_de_bloco = playlist("/tmp/gh-runtime-playlists/entry-return.m3u")
playlist_vinhetas___classic_hits___05___encerramento = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___super_sequencia___05___encerramento = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_beats___05___encerramento = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___conexao_hits___05___encerramento = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___hits_brasil___05___encerramento = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_rock___05___encerramento = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___pop_hits___05___encerramento = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___ultimo_volume___05___encerramento = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))

# Carrega a implementação real da grade após declarar as fontes de teste.
playlist_vhts__classic_hits = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vhts__conexao_hits = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vhts__gospel_beats = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vhts__gospel_club = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vhts__gospel_rock = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vhts__hits_brasil = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vhts__pop_hits = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vhts__super_sequencia = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vhts__ultimo_volume = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___classic_hits___01___abertura = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___classic_hits___02___avisos = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___classic_hits___03___break = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___classic_hits___04___retorno = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___conexao_hits___01___abertura = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___conexao_hits___02___avisos = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___conexao_hits___03___break = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___conexao_hits___04___retorno = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_beats___01___abertura = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_beats___02___avisos = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_beats___03___break = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_beats___04___retorno = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_club___01___abertura = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_club___02___avisos = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_club___03___break = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_club___04___retorno = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_club___05___encerramento = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_rock___01___abertura = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_rock___02___avisos = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_rock___03___break = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___gospel_rock___04___retorno = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___hits_brasil___01___abertura = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___hits_brasil___02___avisos = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___hits_brasil___03___break = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___hits_brasil___04___retorno = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___pop_hits___01___abertura = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___pop_hits___02___avisos = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___pop_hits___03___break = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___pop_hits___04___retorno = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___super_sequencia___01___abertura = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___super_sequencia___02___avisos = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___ultimo_volume___01___abertura = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___ultimo_volume___02___avisos = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___ultimo_volume___03___break = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))
playlist_vinhetas___ultimo_volume___04___retorno = azuracast.utilities.drop_metadata(playlist("/tmp/gh-smoke-empty.m3u"))

%include "/var/azuracast/liquidsoap/gospelhits_schedule.liq"
