# Maestro

Player de música leve para Linux (GTK4 + GStreamer) com **DJ e algoritmo próprios** e
**perfis separados**. O catálogo vem do YouTube Music; a interface, as listas e as
recomendações são do Maestro.

## O que tem

- **DJ Maestro**: tocar uma música solta (da busca, de um artista, do histórico) liga o DJ.
  Ele escolhe as próximas a partir da música atual e do seu gosto, replaneja a cada faixa
  (pular cedo muda o rumo na hora) e mostra o motivo de cada escolha. Músicas que você põe
  na fila são respeitadas. A sessão pode ser salva como lista. Álbuns, listas e mixes tocam
  como são; quando acabam, o DJ assume.
- **Perfis**: cada pessoa tem histórico, curtidas, listas, recomendações e saída de som
  próprios (`~/.local/share/maestro/profiles/<id>/maestro.db`), com atalho próprio no menu.
- **Algoritmo próprio** (`maestro/recommender.py`): aprende com o que o perfil ouve até o fim,
  pula, curte ou rejeita, com meia-vida de 30 dias. O YouTube só fornece candidatos.
- **Sem anúncios**: o áudio é tocado direto (yt-dlp + GStreamer), sem o site.
- **Saída de som por perfil**, trocada na hora sem parar a música.
- **Player flutuante**: capa, controles, volume e a lista "A seguir"; redimensionável e
  sempre por cima. Ligar minimiza o app; fechar não para a música.
- **Gaveta**: ícone na barra superior; fechar a janela mantém a música tocando.
- **Teclas de mídia** e controles do GNOME (MPRIS).
- Leve: ~100 MB tocando (+ ~35 MB do processo da gaveta/player flutuante).

## Instalar

```sh
./build-deb.sh                      # precisa de internet (baixa ytmusicapi e yt-dlp)
sudo apt install ./dist/maestro_2.0.0_all.deb
```

Se o YouTube mudar algo e as músicas pararem de tocar: menu → **Atualizar conexão com o
YouTube** (atualiza o yt-dlp em `~/.local/share/maestro/vendor`).

## Marca e ícones

- `tools/make-logo.py <Outfit[wght].ttf>`: gera o logotipo (M próprio + "aestro" na fonte
  Outfit, OFL) e os ícones do app. Precisa de `fonttools` e do Inkscape.
- `tools/make-icons.py`: gera os ícones de interface a partir de `design/icons.py`.

## Rodar do código-fonte

```sh
pip install --target vendor ytmusicapi yt-dlp yt-dlp-ejs
MAESTRO_VENDOR=$PWD/vendor PYTHONPATH=$PWD python3 -m maestro
```

## Observação

Tocar o áudio fora do site oficial vai contra os termos de uso do YouTube. Pensado para uso
pessoal.
