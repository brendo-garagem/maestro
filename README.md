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
sudo apt install ./dist/maestro_2.1.0_all.deb
```

Se o YouTube mudar algo e as músicas pararem de tocar: menu → **Atualizar conexão com o
YouTube** (atualiza o yt-dlp em `~/.local/share/maestro/vendor`).

## No celular (Android)

A pasta `android/` tem o Maestro para Android 8 ou mais novo: mesma cara, mesmo algoritmo do DJ e
a música num serviço em primeiro plano, que segue tocando com a tela apagada ou em outros apps.

```sh
./build-apk.sh   # precisa do JDK 17+ e do SDK do Android (plataforma 37)
```

Sai em `dist/maestro_<versão>.apk`, assinado com a chave de depuração do computador: gere sempre no
mesmo computador para atualizar sem desinstalar. O gosto e as listas do celular são separados dos do
Linux. Os testes que falam com o YouTube rodam com
`MAESTRO_REDE=1 ./gradlew testDebugUnitTest` dentro de `android/`.

## Marca e ícones

- `tools/make-logo.py <BigShouldersDisplay[wght].ttf>`: gera a marca (direção Cabine): o símbolo de
  três faders que formam o M, o logotipo do app ("MAESTRO" na fonte Big Shoulders Display, OFL), os
  ícones do app e os arquivos-mestre em `design/marca/`. Precisa de `fonttools` e do Inkscape.
- `design/marca/manual/index.html`: manual de identidade visual (símbolo, cores, tipografia, voz e
  aplicações).
- `tools/make-icons.py`: gera os ícones de interface a partir de `design/icons.py`.
- `maestro/fonts/`: Big Shoulders Display (OFL, licença em `OFL.txt`), registrada só para o processo
  do app em `install_theme()`; é a fonte dos títulos em caixa-alta. O tema fica no CSS de
  `maestro/widgets.py`; capturas das telas em `design/telas/`.

## Rodar do código-fonte

```sh
pip install --target vendor ytmusicapi yt-dlp yt-dlp-ejs
MAESTRO_VENDOR=$PWD/vendor PYTHONPATH=$PWD python3 -m maestro
```

## Quando o YouTube bloqueia

Se aparecer "O YouTube pediu login para tocar", o YouTube passou a exigir a verificação
anti-robô para esta conexão. Em **Menu › Login do YouTube…** escolha um perfil de navegador em
que você esteja conectado ao YouTube com uma conta pessoal. O Maestro guarda só qual perfil usar
(por perfil do Maestro); o yt-dlp lê os cookies direto do navegador a cada pedido. Para o
Chrome/Chromium é preciso o `python3-secretstorage` (ou `secretstorage` e `jeepney` em
`~/.local/share/maestro/vendor`).

## Observação

Tocar o áudio fora do site oficial vai contra os termos de uso do YouTube. Pensado para uso
pessoal.
