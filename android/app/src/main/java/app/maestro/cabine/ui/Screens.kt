package app.maestro.cabine.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.maestro.cabine.R
import app.maestro.cabine.data.ArtistCard
import app.maestro.cabine.data.Catalog
import app.maestro.cabine.data.Playlist
import app.maestro.cabine.data.Track
import app.maestro.cabine.data.thumbUrl
import app.maestro.cabine.play.Session
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter

/** De onde vêm as faixas de uma página de lista. */
sealed interface Page {
    data class List(val title: String, val subtitle: String, val tracks: kotlin.collections.List<Track>) : Page
    data class Artist(val card: ArtistCard) : Page
    data object Liked : Page
    data object History : Page
    data class Saved(val playlist: Playlist) : Page
}

class Navigation(val open: (Page) -> Unit, val menu: (Track, Playlist?) -> Unit, val player: () -> Unit)

private val pageEnd = PaddingValues(bottom = 24.dp)

@Composable
fun Loading() = Box(Modifier.fillMaxWidth().padding(32.dp), Alignment.Center) { CircularProgressIndicator(Modifier.size(28.dp), strokeWidth = 3.dp) }

// --- Início --------------------------------------------------------------------

@Composable
fun HomeScreen(session: Session, nav: Navigation) {
    LaunchedEffect(Unit) { if (session.mixes.isNullOrEmpty()) session.refreshHome() }
    val now = remember { LocalDateTime.now() }
    val greeting = when (now.hour) { in 5..11 -> "Bom dia"; in 12..17 -> "Boa tarde"; else -> "Boa noite" }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = pageEnd) {
        item {
            Column(Modifier.padding(start = 20.dp, end = 20.dp, top = 20.dp, bottom = 16.dp)) {
                Kicker(now.format(DateTimeFormatter.ofPattern("dd/MM")) + " · Cabine")
                Title(greeting, size = 40.sp)
            }
        }
        item { Deck(session, nav) }
        val mixes = session.mixes.orEmpty()
        if (mixes.isNotEmpty()) {
            item {
                Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 12.dp, top = 28.dp, bottom = 8.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                    Title("Mixes para agora", size = 24.sp)
                    if (session.homeLoading) CircularProgressIndicator(Modifier.padding(14.dp).size(20.dp), strokeWidth = 2.dp)
                    else IconAction(R.drawable.ic_radio, "Novos mixes") { session.refreshHome() }
                }
            }
            items(mixes.chunked(2)) { pair ->
                Row(Modifier.padding(horizontal = 20.dp, vertical = 6.dp), Arrangement.spacedBy(12.dp)) {
                    pair.forEach { mix ->
                        Crate(mix, Modifier.weight(1f), { session.playList(mix.tracks, name = mix.title) }) {
                            nav.open(Page.List(mix.title, mix.subtitle, mix.tracks))
                        }
                    }
                    if (pair.size == 1) Spacer(Modifier.weight(1f))
                }
            }
        } else if (session.trending.isNotEmpty()) {
            item { Title("Em alta no Brasil", Modifier.padding(start = 20.dp, top = 28.dp, bottom = 12.dp), 24.sp) }
            item { ArtistStrip(session.trending, nav) }
            item { Empty("Ouça e curta algumas músicas: os seus mixes aparecem aqui.") }
        } else if (session.homeLoading) {
            item { Loading() }
        } else if (session.homeFailed) {
            item {
                Column(Modifier.padding(20.dp), Arrangement.spacedBy(12.dp)) {
                    Body("Não consegui montar os mixes. Verifique a internet.", color = Cabine.Mudo, maxLines = 3)
                    Action("Tentar de novo", R.drawable.ic_radio) { session.refreshHome() }
                }
            }
        }
    }
}

/** A mesa do DJ: o que está no ar e o quanto ele arrisca. */
@Composable
private fun Deck(session: Session, nav: Navigation) {
    val shape = RoundedCornerShape(20.dp)
    Column(Modifier.padding(horizontal = 20.dp).clip(shape).background(Cabine.Painel).border(1.dp, Cabine.Painel2, shape).padding(16.dp),
        Arrangement.spacedBy(16.dp)) {
        val track = session.current
        if (track == null) {
            Column {
                Kicker("DJ Maestro · pronto", color = Cabine.Sinal)
                Title("O DJ escolhe por você", size = 30.sp, maxLines = 2)
                Body("Toque qualquer música ou comece por aqui: as próximas mudam com o que você curte e pula.", color = Cabine.Mudo, maxLines = 4)
            }
            Action(if (session.djThinking) "Escolhendo…" else "Começar o DJ", R.drawable.ic_play, Modifier.fillMaxWidth(), primary = true) { session.startDj() }
        } else {
            Row(Modifier.clip(RoundedCornerShape(12.dp)).clickable(onClickLabel = "Abrir o player", onClick = nav.player),
                Arrangement.spacedBy(16.dp), Alignment.CenterVertically) {
                Cover(track.cover(400), Modifier.size(116.dp), 14.dp)
                Column(Modifier.weight(1f)) {
                    OnAir(session)
                    Title(track.title, size = 26.sp, maxLines = 2)
                    Body(track.artistNames, color = Cabine.Mudo)
                    track.reason?.let { Body(it, color = Cabine.Sinal, size = 12.sp, maxLines = 2) }
                }
            }
            Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp)) {
                PlayButton(session.playing) { session.toggle() }
                Action("Pular", R.drawable.ic_next, Modifier.weight(1f)) { session.next() }
                val liked = session.rating > 0
                Action("Curti", if (liked) R.drawable.ic_heart_filled else R.drawable.ic_heart, Modifier.weight(1f)) { session.rate(1) }
            }
            if (!session.djActive) Action(if (session.djThinking) "Escolhendo…" else "Passar para o DJ", R.drawable.ic_dj, Modifier.fillMaxWidth()) { session.startDj() }
        }
        DiscoveryFader(session.discovery, session::changeDiscovery)
    }
}

@Composable
fun OnAir(session: Session, modifier: Modifier = Modifier) {
    val state = when { session.loading -> "Carregando"; session.playing -> "No ar"; else -> "Em pausa" }
    val from = if (session.djActive) "DJ Maestro" else session.source
    Kicker(listOfNotNull(state, from).joinToString(" · "), modifier, if (session.playing) Cabine.Sinal else Cabine.Mudo)
}

@Composable
private fun ArtistStrip(artists: List<ArtistCard>, nav: Navigation) =
    LazyRow(contentPadding = PaddingValues(horizontal = 14.dp)) {
        items(artists, key = { it.id }) { artist ->
            Column(Modifier.width(100.dp).clip(RoundedCornerShape(12.dp)).clickable { nav.open(Page.Artist(artist)) }.padding(6.dp),
                horizontalAlignment = Alignment.CenterHorizontally) {
                Cover(thumbUrl(artist.thumb, 240), Modifier.size(84.dp).clip(CircleShape), 42.dp)
                Spacer(Modifier.height(6.dp))
                Body(artist.name, size = 13.sp, weight = FontWeight.Medium)
            }
        }
    }

// --- Buscar --------------------------------------------------------------------

/** Vive fora da tela para o resultado continuar lá ao voltar de outra aba. */
class SearchState {
    var text by mutableStateOf("")
    var attempt by mutableIntStateOf(0)
    var done by mutableStateOf<Pair<String, Int>?>(null)
    var songs by mutableStateOf(emptyList<Track>())
    var artists by mutableStateOf(emptyList<ArtistCard>())
    var failed by mutableStateOf(false)
}

@Composable
fun SearchScreen(session: Session, state: SearchState, nav: Navigation) {
    val focus = LocalFocusManager.current
    val query = state.text.trim()
    LaunchedEffect(query, state.attempt) {
        if (query.length < 2) {
            state.songs = emptyList(); state.artists = emptyList(); state.done = null; state.failed = false
            return@LaunchedEffect
        }
        if (state.done == query to state.attempt) return@LaunchedEffect
        delay(450)
        try {
            coroutineScope {
                val songs = async(Dispatchers.IO) { Catalog.searchSongs(query) }
                val artists = async(Dispatchers.IO) { runCatching { Catalog.searchArtists(query) }.getOrDefault(emptyList()) }
                state.songs = songs.await()
                state.artists = artists.await().take(8)
            }
            state.failed = false
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            state.songs = emptyList(); state.artists = emptyList(); state.failed = true
        }
        state.done = query to state.attempt
    }
    Column(Modifier.fillMaxSize()) {
        Title("O que vamos ouvir?", Modifier.padding(start = 20.dp, end = 20.dp, top = 24.dp, bottom = 12.dp), 32.sp)
        Row(Modifier.padding(horizontal = 20.dp).fillMaxWidth().height(56.dp).clip(RoundedCornerShape(14.dp)).background(Cabine.Painel2)
            .padding(start = 16.dp, end = 4.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
            Glyph(R.drawable.ic_search, null, tint = Cabine.Mudo)
            BasicTextField(state.text, { state.text = it }, Modifier.weight(1f), singleLine = true,
                textStyle = TextStyle(Cabine.Papel, 17.sp), cursorBrush = SolidColor(Cabine.Sinal),
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                keyboardActions = KeyboardActions(onSearch = { focus.clearFocus() }),
                decorationBox = { field -> Box { if (state.text.isEmpty()) Body("Música ou artista", color = Cabine.Mudo, size = 17.sp); field() } })
            if (state.text.isNotEmpty()) IconAction(R.drawable.ic_close, "Limpar", size = 18.dp, tint = Cabine.Mudo) { state.text = "" }
        }
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(top = 16.dp, bottom = 24.dp)) {
            when {
                query.length < 2 -> item { Empty("Toque uma música e o DJ cuida das próximas. Segure uma faixa para pôr na fila ou numa lista.") }
                state.done?.first != query && state.songs.isEmpty() || state.done?.second != state.attempt && state.failed -> item { Loading() }
                state.failed -> item {
                    Column(Modifier.padding(horizontal = 20.dp), Arrangement.spacedBy(12.dp)) {
                        Body("A busca não respondeu. Verifique a internet.", color = Cabine.Mudo, maxLines = 3)
                        Action("Tentar de novo", R.drawable.ic_search) { state.attempt++ }
                    }
                }
                state.songs.isEmpty() && state.artists.isEmpty() -> item { Empty("Nada encontrado para “$query”.") }
                else -> {
                    if (state.artists.isNotEmpty()) {
                        item { Kicker("Artistas", Modifier.padding(start = 20.dp, bottom = 6.dp)) }
                        item { ArtistStrip(state.artists, nav) }
                    }
                    item { Kicker("Músicas", Modifier.padding(start = 20.dp, top = 16.dp, bottom = 6.dp)) }
                    items(state.songs, key = { it.videoId }) { track ->
                        TrackRow(track, track.videoId == session.current?.videoId, onMenu = { focus.clearFocus(); nav.menu(track, null) }) {
                            focus.clearFocus()
                            session.playTrack(track)
                        }
                    }
                }
            }
        }
    }
}

// --- Biblioteca ----------------------------------------------------------------

@Composable
fun LibraryScreen(session: Session, nav: Navigation, onNew: () -> Unit) {
    val version = session.libraryVersion
    val playlists = remember(version) { session.store.playlists() }
    val liked = remember(version) { session.store.liked().size }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = pageEnd) {
        item { Title("Biblioteca", Modifier.padding(start = 20.dp, top = 24.dp, bottom = 12.dp), 40.sp) }
        item { Shelf(R.drawable.ic_heart_filled, "Curtidas", songs(liked)) { nav.open(Page.Liked) } }
        item { Shelf(R.drawable.ic_history, "Histórico", "O que você ouviu por último") { nav.open(Page.History) } }
        item {
            Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 12.dp, top = 20.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                Title("Suas listas", size = 24.sp)
                IconAction(R.drawable.ic_add, "Nova lista", onClick = onNew)
            }
        }
        if (playlists.isEmpty()) item { Empty("Crie uma lista no botão + ou guarde o set do DJ pelo player.") }
        items(playlists, key = { it.id }) { list -> Shelf(R.drawable.ic_library, list.name, songs(list.count)) { nav.open(Page.Saved(list)) } }
    }
}

private fun songs(count: Int) = if (count == 1) "1 música" else "$count músicas"

@Composable
private fun Shelf(icon: Int, title: String, detail: String, onClick: () -> Unit) =
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 20.dp, vertical = 8.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically) {
        Box(Modifier.size(52.dp).clip(RoundedCornerShape(12.dp)).background(Cabine.Painel2), Alignment.Center) { Glyph(icon, null, tint = Cabine.Sinal) }
        Column {
            Body(title, weight = FontWeight.Medium, size = 16.sp)
            Body(detail, color = Cabine.Mudo, size = 13.sp)
        }
    }

// --- Página de lista (mix, artista, curtidas, histórico, playlist) --------------

@Composable
fun ListScreen(session: Session, page: Page, nav: Navigation, onBack: () -> Unit, onDelete: (Playlist) -> Unit) {
    var attempt by remember { mutableIntStateOf(0) }
    val version = if (page is Page.Artist) 0 else session.libraryVersion
    val result by produceState<Result<List<Track>>?>(null, page, version, attempt) {
        value = withContext(Dispatchers.IO) {
            runCatching {
                when (page) {
                    is Page.List -> page.tracks
                    is Page.Artist -> Catalog.artistSongs(page.card.id)
                    Page.Liked -> session.store.liked()
                    Page.History -> session.store.history()
                    is Page.Saved -> session.store.playlistTracks(page.playlist.id)
                }
            }
        }
    }
    val (kicker, title, subtitle) = when (page) {
        is Page.List -> Triple("Mix", page.title, page.subtitle)
        is Page.Artist -> Triple("Artista", page.card.name, "Mais tocadas")
        Page.Liked -> Triple("Biblioteca", "Curtidas", "O DJ aprende com elas")
        Page.History -> Triple("Biblioteca", "Histórico", "O que você ouviu por último")
        is Page.Saved -> Triple("Lista", page.playlist.name, "")
    }
    val tracks = result?.getOrNull()
    LazyColumn(Modifier.fillMaxSize(), contentPadding = pageEnd) {
        item {
            Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp), Arrangement.SpaceBetween) {
                IconAction(R.drawable.ic_back, "Voltar", onClick = onBack)
                if (page is Page.Saved) IconAction(R.drawable.ic_trash, "Apagar lista", tint = Cabine.Mudo) { onDelete(page.playlist) }
            }
        }
        item {
            Row(Modifier.padding(horizontal = 20.dp), Arrangement.spacedBy(16.dp), Alignment.CenterVertically) {
                val art = if (page is Page.Artist) thumbUrl(page.card.thumb, 400) else tracks?.firstOrNull()?.cover(400)
                Cover(art, Modifier.size(112.dp), if (page is Page.Artist) 56.dp else 14.dp)
                Column {
                    Kicker(kicker, color = Cabine.Sinal)
                    Title(title, size = 30.sp, maxLines = 3)
                    if (subtitle.isNotEmpty()) Body(subtitle, color = Cabine.Mudo, size = 13.sp, maxLines = 2)
                    tracks?.let { Body(songs(it.size), color = Cabine.Mudo, size = 13.sp) }
                }
            }
        }
        when {
            result == null -> item { Loading() }
            tracks == null -> item {
                Column(Modifier.padding(20.dp), Arrangement.spacedBy(12.dp)) {
                    Body("Não consegui abrir. Verifique a internet.", color = Cabine.Mudo, maxLines = 3)
                    Action("Tentar de novo", R.drawable.ic_radio) { attempt++ }
                }
            }
            tracks.isEmpty() -> item { Empty("Nada aqui ainda.") }
            else -> {
                item {
                    Row(Modifier.padding(20.dp), Arrangement.spacedBy(8.dp)) {
                        Action("Tocar", R.drawable.ic_play, Modifier.weight(1f), primary = true) { session.playList(tracks, name = title) }
                        Action("Misturar", R.drawable.ic_shuffle, Modifier.weight(1f)) { session.playList(tracks, shuffle = true, name = title) }
                    }
                }
                itemsIndexed(tracks, key = { _, t -> t.videoId }) { i, track ->
                    TrackRow(track, track.videoId == session.current?.videoId, i + 1, note = track.reason,
                        onMenu = { nav.menu(track, (page as? Page.Saved)?.playlist) }) { session.playList(tracks, i, name = title) }
                }
            }
        }
    }
}
