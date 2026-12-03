# Radio Gospel Hits - grade semanal e rotacao comercial
# Liquidsoap 2.4.6 | America/Sao_Paulo
#
# Este arquivo e carregado automaticamente pelo ConfigWriter depois que
# as playlists nativas da estacao foram declaradas.
#
# Regra comercial: 6 faixas musicais, seguidas por um bloco com:
# saida de bloco, 3 anuncios intercalados por vinhetas, retorno de bloco.
# Super Sequencia (12h-13h) permanece sem comerciais internos.

time.zone.set("America/Sao_Paulo")

# Converte uma playlist request-based em uma source Liquidsoap comum,
# remontando todas as trilhas (audio, metadata e track_marks).
# Isso preserva os metadados da musica e evita expor queue:[request]
# dentro de operadores que combinam fontes heterogeneas.
def gh_source(s) =
  let {audio=gh_audio, metadata=gh_metadata, track_marks=gh_track_marks} = source.tracks(s)
  source({audio=gh_audio, metadata=gh_metadata, track_marks=gh_track_marks})
end

# Fontes auxiliares para sequencias finitas.
gh_playlist_dir = "/var/azuracast/stations/gospelhits/playlists/"
gh_once_counter = ref(0)

# Uma unica fonte falha compartilhada representa "nao anexar faixa".
# Reutiliza-la evita criar centenas de source.fail() dinamicos por callback.
gh_append_noop = source.fail()

# Cria uma instancia nova de playlist a cada chamada, com ID exclusivo.
def gh_once_m3u(nome, modo) =
  gh_once_counter := gh_once_counter() + 1
  gh_source(
    once(
      azuracast.utilities.drop_metadata(
        playlist(
          id="gh_once_" ^ string(gh_once_counter()),
          mime_type="audio/x-mpegurl",
          mode=modo,
          loop=false,
          prefetch=1,
          reload_mode="watch",
          gh_playlist_dir ^ nome
        )
      )
    )
  )
end

# Remove caminhos repetidos antes do sorteio. A selecao por posicao, sozinha,
# nao impediria repetir a mesma midia se ela aparecesse duas vezes no M3U.
def gh_path_key(arquivo) =
  # playlist.files() pode devolver o caminho anotado como:
  # annotate:extinf_duration="...",song="Titulo":/caminho/arquivo.mp3
  # A chave de unicidade deve ser o caminho real, nao os metadados variaveis.
  partes = string.split(separator=":", arquivo)
  if list.length(partes) > 1 and list.hd(partes) == "annotate" then
    list.nth(partes, list.length(partes) - 1)
  else
    arquivo
  end
end

def gh_unique_paths(arquivos) =
  list.fold(
    fun (unicos, arquivo) ->
      if list.exists(
        fun (existente) -> gh_path_key(existente) == gh_path_key(arquivo),
        unicos
      ) then
        unicos
      else
        list.append(unicos, [arquivo])
      end,
    [],
    arquivos
  )
end

# Monta a lista deterministica em formato (anuncio, VHT, anuncio, VHT, anuncio).
# Separar selecao e reproducao permite testar a ordem e a unicidade sem audio real.
def gh_selecionar_anuncios_com_vhts() =
  anuncios = gh_unique_paths(list.filter(
    fun (arquivo) -> string.length(arquivo) > 0,
    playlist.files(
      mime_type="audio/x-mpegurl",
      gh_playlist_dir ^ "playlist_compartilhado___comerciais___anuncios.m3u"
    )
  ))
  vhts = gh_unique_paths(list.filter(
    fun (arquivo) -> string.length(arquivo) > 0,
    playlist.files(
      mime_type="audio/x-mpegurl",
      gh_playlist_dir ^ "playlist_compartilhado___comerciais___vhts_entre_comerciais.m3u"
    )
  ))
  if list.length(anuncios) < 3 or list.length(vhts) < 2 then
    []
  else
    anuncios_sorteados = list.prefix(3, list.shuffle(anuncios))
    vhts_sorteadas = list.prefix(2, list.shuffle(vhts))
    [
      list.hd(anuncios_sorteados),
      list.hd(vhts_sorteadas),
      list.hd(list.tl(anuncios_sorteados)),
      list.hd(list.tl(vhts_sorteadas)),
      list.hd(list.tl(list.tl(anuncios_sorteados)))
    ]
  end
end

# Uma unica playlist.list finita pre-carrega as cinco faixas antes da execucao.
def gh_bloco_anuncios_com_vhts() =
  gh_once_counter := gh_once_counter() + 1
  id_bloco = "gh_anuncios_vhts_bloco_" ^ string(gh_once_counter())
  midias = gh_selecionar_anuncios_com_vhts()
  if list.length(midias) != 5 then
    log("GOSPEL HITS: ERRO - faltam 3 institucionais distintos ou 2 VHTs distintas")
    source.fail()
  else
    log("GOSPEL HITS: bloco comercial preparado com 3 institucionais e 2 VHTs sem repeticao")
    gh_source(
      azuracast.utilities.drop_metadata(
        playlist.list(
          id=id_bloco,
          mode="normal",
          loop=false,
          prefetch=5,
          midias
        )
      )
    )
  end
end

# Carrega o RETORNO especifico como uma lista finita e validada de arquivos.
# Nao reutiliza a playlist generica de uma faixa: cada retorno de programa recebe
# uma fonte propria, com ID unico, e todos os itens do M3U sao consumidos.
def gh_retorno_programa(arquivo_retorno) =
  if arquivo_retorno == "" then
    []
  else
    caminho_retorno = gh_playlist_dir ^ arquivo_retorno
    arquivos_retorno = list.filter(
      fun (arquivo) -> string.length(arquivo) > 0,
      playlist.files(
        mime_type="audio/x-mpegurl",
        caminho_retorno
      )
    )
    if list.length(arquivos_retorno) == 0 then
      log("GOSPEL HITS: ERRO - playlist de retorno especifica vazia ou sem arquivos: " ^ arquivo_retorno)
      []
    else
      gh_once_counter := gh_once_counter() + 1
      id_retorno = "gh_retorno_programa_" ^ string(gh_once_counter())
      log("GOSPEL HITS: retorno especifico preparado: " ^ arquivo_retorno)
      [
        gh_source(
          azuracast.utilities.drop_metadata(
            playlist.list(
              id=id_retorno,
              mode="normal",
              loop=false,
              prefetch=1,
              arquivos_retorno
            )
          )
        )
      ]
    end
  end
end

# Bloco comercial unico para a rotacao geral, programas e Top Hits.
# Os itens de cada fonte sao preparados juntos e reproduzidos ate a fonte terminar.
def gh_bloco_comercial_finito(arquivo_break, arquivo_retorno) =
  # Cada instancia dinamica recebe um ID proprio, inclusive na rotacao geral.
  gh_once_counter := gh_once_counter() + 1
  id_comercial = "gh_comercial_finito_" ^ string(gh_once_counter())
  fontes_break =
    if arquivo_break == "" then
      []
    else
      [gh_once_m3u(arquivo_break, "normal")]
    end
  fontes_retorno = gh_retorno_programa(arquivo_retorno)
  fontes = list.append(
    list.append(
      list.append(
        fontes_break,
        [gh_once_m3u("playlist_compartilhado___comerciais___saida_de_bloco.m3u", "normal")]
      ),
      [gh_bloco_anuncios_com_vhts()]
    ),
    list.append(
      [gh_once_m3u("playlist_compartilhado___comerciais___volta_de_bloco.m3u", "normal")],
      fontes_retorno
    )
  )
  sequence(
    id=id_comercial,
    merge=false,
    single_track=false,
    fontes
  )
end

# Conta somente as musicas. As cinco primeiras recebem ponte;
# a sexta vai diretamente para o bloco comercial, sem ponte.
def gh_append_callback(contador, id_fluxo, arquivo_ponte, arquivo_break, arquivo_retorno, metadata) =
  contador := contador() + 1
  if contador() >= 6 then
    contador := 0
    log("GOSPEL HITS: bloco comercial direto apos a sexta musica em " ^ id_fluxo)
    gh_bloco_comercial_finito(arquivo_break, arquivo_retorno)
  else
    if arquivo_ponte == "" then
      gh_append_noop
    else
      gh_once_m3u(arquivo_ponte, "random")
    end
  end
end

# Append conta somente as musicas: as cinco primeiras recebem ponte;
# a sexta segue diretamente para o bloco comercial, sem ponte.
def gh_musica_com_ponte_e_comercial(id_fluxo, musica, arquivo_ponte, arquivo_break, arquivo_retorno) =
  contador = ref(0)
  append(
    id=id_fluxo,
    merge=false,
    gh_source(musica),
    fun (metadata) ->
      gh_append_callback(contador, id_fluxo, arquivo_ponte, arquivo_break, arquivo_retorno, metadata)
  )
end

# A Super Sequencia recebe uma ponte apos cada musica e nunca recebe comerciais internos.
def gh_musica_com_ponte_sem_comercial(id_fluxo, musica, arquivo_ponte) =
  append(
    id=id_fluxo,
    merge=false,
    gh_source(musica),
    fun (metadata) -> gh_once_m3u(arquivo_ponte, "random")
  )
end

# Fontes de reproducao dos programas. Cada fluxo tem seu proprio contador
# e usa a ponte especifica do programa antes do bloco comercial finito.
gh_classic_hits = gh_musica_com_ponte_e_comercial(
  "gh_classic_hits",
  playlist_classic_hits,
  "playlist_vhts__classic_hits.m3u",
  "playlist_vinhetas___classic_hits___03___break.m3u",
  "playlist_vinhetas___classic_hits___04___retorno.m3u"
)

# Bloco comercial exclusivo deste programa: BREAK antes dos anuncios
# e RETORNO depois da vinheta compartilhada de volta.
gh_gospel_beats = gh_musica_com_ponte_e_comercial(
  "gh_gospel_beats",
  playlist_gospel_beats,
  "playlist_vhts__gospel_beats.m3u",
  "playlist_vinhetas___gospel_beats___03___break.m3u",
  "playlist_vinhetas___gospel_beats___04___retorno.m3u"
)

# Bloco comercial exclusivo deste programa: BREAK antes dos anuncios
# e RETORNO depois da vinheta compartilhada de volta.
gh_conexao_hits = gh_musica_com_ponte_e_comercial(
  "gh_conexao_hits",
  playlist_conexao_hits,
  "playlist_vhts__conexao_hits.m3u",
  "playlist_vinhetas___conexao_hits___03___break.m3u",
  "playlist_vinhetas___conexao_hits___04___retorno.m3u"
)

# Bloco comercial exclusivo deste programa: BREAK antes dos anuncios
# e RETORNO depois da vinheta compartilhada de volta.
gh_hits_brasil = gh_musica_com_ponte_e_comercial(
  "gh_hits_brasil",
  playlist_hits_brasil,
  "playlist_vhts__hits_brasil.m3u",
  "playlist_vinhetas___hits_brasil___03___break.m3u",
  "playlist_vinhetas___hits_brasil___04___retorno.m3u"
)

# Bloco comercial exclusivo deste programa: BREAK antes dos anuncios
# e RETORNO depois da vinheta compartilhada de volta.
gh_gospel_rock = gh_musica_com_ponte_e_comercial(
  "gh_gospel_rock",
  playlist_gospel_rock,
  "playlist_vhts__gospel_rock.m3u",
  "playlist_vinhetas___gospel_rock___03___break.m3u",
  "playlist_vinhetas___gospel_rock___04___retorno.m3u"
)

# Bloco comercial exclusivo deste programa: BREAK antes dos anuncios
# e RETORNO depois da vinheta compartilhada de volta.
gh_pop_hits = gh_musica_com_ponte_e_comercial(
  "gh_pop_hits",
  playlist_pop_hits,
  "playlist_vhts__pop_hits.m3u",
  "playlist_vinhetas___pop_hits___03___break.m3u",
  "playlist_vinhetas___pop_hits___04___retorno.m3u"
)

# Bloco comercial exclusivo deste programa: BREAK antes dos anuncios
# e RETORNO depois da vinheta compartilhada de volta.
gh_ultimo_volume = gh_musica_com_ponte_e_comercial(
  "gh_ultimo_volume",
  playlist_ultimo_volume,
  "playlist_vhts__ultimo_volume.m3u",
  "playlist_vinhetas___ultimo_volume___03___break.m3u",
  "playlist_vinhetas___ultimo_volume___04___retorno.m3u"
)

# Bloco comercial exclusivo deste programa: BREAK antes dos anuncios
# e RETORNO depois da vinheta compartilhada de volta.
gh_gospel_club = gh_musica_com_ponte_e_comercial(
  "gh_gospel_club",
  playlist_gospel_club,
  "playlist_vhts__gospel_club.m3u",
  "playlist_vinhetas___gospel_club___03___break.m3u",
  "playlist_vinhetas___gospel_club___04___retorno.m3u"
)

# Blocos de entrada: o horario da grade e o horario previsto.
# track_sensitive=true deixa a musica anterior terminar; so depois disso
# executa o bloco comercial de entrada, o aviso especifico e a abertura.
# Cada aviso toca imediatamente apos o primeiro anuncio do bloco.
gh_entrada_super_sequencia = sequence(
  id="gh_entrada_super_sequencia",
  merge=false,
  single_track=false,
  [
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___super_sequencia___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___super_sequencia___01___abertura)
  ]
)

gh_entrada_classic_hits = sequence(
  id="gh_entrada_classic_hits",
  merge=false,
  single_track=false,
  [
    # Super Sequencia termina sem BREAK/RETORNO proprios.
    # A transicao das 13h usa somente o bloco comercial compartilhado.
    once(playlist_vinhetas___super_sequencia___05___encerramento),
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___classic_hits___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___classic_hits___01___abertura)
  ]
)

gh_entrada_gospel_beats = sequence(
  id="gh_entrada_gospel_beats",
  merge=false,
  single_track=false,
  [
    once(playlist_vinhetas___classic_hits___05___encerramento),
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___gospel_beats___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___gospel_beats___01___abertura)
  ]
)

gh_entrada_conexao_hits = sequence(
  id="gh_entrada_conexao_hits",
  merge=false,
  single_track=false,
  [
    once(playlist_vinhetas___gospel_beats___05___encerramento),
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___conexao_hits___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___conexao_hits___01___abertura)
  ]
)

gh_entrada_hits_brasil = sequence(
  id="gh_entrada_hits_brasil",
  merge=false,
  single_track=false,
  [
    once(playlist_vinhetas___conexao_hits___05___encerramento),
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___hits_brasil___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___hits_brasil___01___abertura)
  ]
)

gh_entrada_gospel_rock = sequence(
  id="gh_entrada_gospel_rock",
  merge=false,
  single_track=false,
  [
    once(playlist_vinhetas___conexao_hits___05___encerramento),
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___gospel_rock___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___gospel_rock___01___abertura)
  ]
)

gh_entrada_pop_hits = sequence(
  id="gh_entrada_pop_hits",
  merge=false,
  single_track=false,
  [
    once(playlist_vinhetas___gospel_rock___05___encerramento),
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___pop_hits___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___pop_hits___01___abertura)
  ]
)

gh_entrada_ultimo_volume = sequence(
  id="gh_entrada_ultimo_volume",
  merge=false,
  single_track=false,
  [
    # 18h-21h e rotacao geral; nao ha encerramento da Conexao Hits aqui.
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___ultimo_volume___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___ultimo_volume___01___abertura)
  ]
)

gh_entrada_gospel_club = sequence(
  id="gh_entrada_gospel_club",
  merge=false,
  single_track=false,
  [
    # Na sexta-feira, 18h-21h e rotacao geral; nao ha programa anterior.
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___gospel_club___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___gospel_club___01___abertura)
  ]
)

# No sabado, o Gospel Club recebe o encerramento do Pop Hits.
gh_entrada_gospel_club_sabado = sequence(
  id="gh_entrada_gospel_club_sabado",
  merge=false,
  single_track=false,
  [
    once(playlist_vinhetas___pop_hits___05___encerramento),
    once(playlist_compartilhado___comerciais___saida_de_bloco),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_vinhetas___gospel_club___02___avisos),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___vhts_entre_comerciais),
    once(playlist_compartilhado___comerciais___anuncios),
    once(playlist_compartilhado___comerciais___volta_de_bloco),
    once(playlist_vinhetas___gospel_club___01___abertura)
  ]
)

gh_super_sequencia_musical = gh_musica_com_ponte_sem_comercial(
  "gh_super_sequencia",
  playlist_super_sequencia,
  "playlist_vhts__super_sequencia.m3u"
)
gh_programa_super_sequencia = sequence(single_track=false, [gh_entrada_super_sequencia, gh_super_sequencia_musical])
gh_programa_classic_hits = sequence(single_track=false, [gh_entrada_classic_hits, gh_classic_hits])
gh_programa_gospel_beats = sequence(single_track=false, [gh_entrada_gospel_beats, gh_gospel_beats])
gh_programa_conexao_hits = sequence(single_track=false, [gh_entrada_conexao_hits, gh_conexao_hits])
gh_programa_hits_brasil = sequence(single_track=false, [gh_entrada_hits_brasil, gh_hits_brasil])
gh_programa_gospel_rock = sequence(single_track=false, [gh_entrada_gospel_rock, gh_gospel_rock])
gh_programa_pop_hits = sequence(single_track=false, [gh_entrada_pop_hits, gh_pop_hits])
gh_programa_ultimo_volume = sequence(single_track=false, [gh_entrada_ultimo_volume, gh_ultimo_volume])
gh_programa_gospel_club = sequence(single_track=false, [gh_entrada_gospel_club, gh_gospel_club])
gh_programa_gospel_club_sabado = sequence(single_track=false, [gh_entrada_gospel_club_sabado, gh_gospel_club])


# Top Hits: 13 pares de vinheta + musica (10 posicoes e 3 destaques).
# A pausa comercial entra depois das seis musicas do ranking (#10 a #5).
# A playlist gerada e mantida em loop/watch para poder ser reutilizada semanalmente.
gh_top_hits_counter = ref(0)
gh_top_hits_time = time.predicate("6w and 10h-11h")
gh_top_hits_started = ref(false)
gh_top_hits_completed = ref(false)

def gh_top_hits_closing() =
  gh_once_m3u("playlist_encerramento_top_hits.m3u", "normal")
end

def gh_top_hits_ready() =
  if not gh_top_hits_time() then
    gh_top_hits_counter := 0
    gh_top_hits_started := false
    gh_top_hits_completed := false
    false
  else
    if gh_top_hits_started() then
      not gh_top_hits_completed()
    else
      if file.exists("/var/azuracast/stations/gospelhits/temp/top_hits_ready") then
        gh_top_hits_started := true
        gh_top_hits_counter := 0
        true
      else
        false
      end
    end
  end
end

# The chart source contains 26 entries: 13 recorded VHTs and 13 songs.
# Keep the append callback return contract as a source in every branch.
def gh_top_hits_after_track(metadata) =
  gh_top_hits_counter := gh_top_hits_counter() + 1
  if gh_top_hits_counter() == 16 then
    log("GOSPEL HITS: Top Hits chegou a seis musicas do ranking; iniciando intervalo comercial")
    gh_bloco_comercial_finito(
      "playlist_break_top_hits.m3u",
      "playlist_volta_de_broco_top_hits.m3u"
    )
  else
    if gh_top_hits_counter() >= 26 then
      log("GOSPEL HITS: ranking concluido; executando encerramento do Top Hits")
      gh_top_hits_completed := true
      gh_top_hits_closing()
    else
      gh_append_noop
    end
  end
end

gh_entrada_top_hits = sequence(
  id="gh_entrada_top_hits",
  merge=false,
  single_track=false,
  [
    gh_once_m3u("playlist_compartilhado___comerciais___saida_de_bloco.m3u", "normal"),
    gh_once_m3u("playlist_compartilhado___comerciais___anuncios.m3u", "random"),
    gh_once_m3u("playlist_aviso___top_hits.m3u", "normal"),
    gh_once_m3u("playlist_compartilhado___comerciais___vhts_entre_comerciais.m3u", "normal"),
    gh_once_m3u("playlist_compartilhado___comerciais___anuncios.m3u", "random"),
    gh_once_m3u("playlist_compartilhado___comerciais___vhts_entre_comerciais.m3u", "normal"),
    gh_once_m3u("playlist_compartilhado___comerciais___anuncios.m3u", "random"),
    gh_once_m3u("playlist_compartilhado___comerciais___volta_de_bloco.m3u", "normal"),
    gh_once_m3u("playlist_abertura_top_hits.m3u", "normal")
  ]
)

gh_top_hits_musical = append(
  id="gh_top_hits_musical",
  merge=false,
  gh_source(
    playlist(
      id="gh_top_hits_finite_playlist",
      mime_type="audio/x-mpegurl",
      mode="normal",
      loop=false,
      reload_mode="watch",
      gh_playlist_dir ^ "playlist_top_hits.m3u"
    )
  ),
  fun (metadata) -> gh_top_hits_after_track(metadata)
)

gh_programa_top_hits = sequence(
  id="gh_programa_top_hits",
  single_track=false,
  [
    gh_entrada_top_hits,
    gh_top_hits_musical
  ]
)

# A Rotacao Geral e Advanced: o AutoDJ nao a seleciona automaticamente.
# O AzuraCast expoe sua playlist gerenciada como playlist_rotacao_geral;
# a grade a consome somente fora das janelas de programas especiais.
gh_autodj_rotacao_geral = playlist_rotacao_geral

gh_rotacao_geral = gh_musica_com_ponte_e_comercial(
  "gh_rotacao_geral",
  gh_autodj_rotacao_geral,
  "playlist_vinhetas_pontes_28rotacao_geral29.m3u",
  "",
  ""
)

# Encerramento dos programas que terminam a grade diaria.
# predicate.activates garante uma unica execucao na virada para 00h;
# depois do encerramento, a emissora volta para a rotacao geral.
gh_fechamento_diario = switch(
  id="gh_fechamento_diario",
  track_sensitive=true,
  [
    # Domingo: a Super Sequencia e o ultimo programa do dia.
    (
      predicate.activates({0w and 13h}),
      once(playlist_vinhetas___super_sequencia___05___encerramento)
    ),
    # Segunda a sexta: Hits Brasil encerra as 18h e retorna a rotacao geral.
    (
      predicate.activates({(1w or 2w or 3w or 4w or 5w) and 18h}),
      once(playlist_vinhetas___hits_brasil___05___encerramento)
    ),
    (
      predicate.activates({(1w or 2w or 3w or 4w) and 0h}),
      once(playlist_vinhetas___ultimo_volume___05___encerramento)
    ),
    (
      predicate.activates({(5w or 6w) and 0h}),
      once(playlist_vinhetas___gospel_club___05___encerramento)
    ),
    ({true}, gh_rotacao_geral)
  ]
)

# Grade semanal: o bloco de entrada toca antes de cada programa.
# O switch e track-sensitive para nao cortar a musica anterior.
gh_grade_semanal = switch(
  id="gh_grade_semanal",
  track_sensitive=true,
  [
    (gh_top_hits_ready, gh_programa_top_hits),
    ({12h-13h}, gh_programa_super_sequencia),

    ({(1w or 2w or 3w or 4w or 5w or 6w) and 13h-14h}, gh_programa_classic_hits),
    ({(1w or 2w or 3w or 4w or 5w or 6w) and 14h-15h}, gh_programa_gospel_beats),
    ({(1w or 2w or 3w or 4w or 5w or 6w) and 15h-17h}, gh_programa_conexao_hits),

    ({(1w or 2w or 3w or 4w or 5w) and 17h-18h}, gh_programa_hits_brasil),
    ({6w and 17h-18h}, gh_programa_gospel_rock),
    ({6w and 18h-21h}, gh_programa_pop_hits),

    ({(1w or 2w or 3w or 4w) and 21h-24h}, gh_programa_ultimo_volume),
    ({5w and 21h-24h}, gh_programa_gospel_club),
    ({6w and 21h-24h}, gh_programa_gospel_club_sabado),
    # Fora dos horarios de programas, executa encerramentos diarios ou rotacao geral.
    ({true}, gh_fechamento_diario)
  ]
)

# O switch escolhe a grade pelo horario, nao pela disponibilidade momentanea.
# mksafe preenche uma eventual espera com silencio, impedindo que o AutoDJ padrao
# invada uma sequencia comercial ou corte o inicio da proxima faixa.
radio = mksafe(gh_grade_semanal)

log("GOSPEL HITS: grade semanal e blocos comerciais carregados")
