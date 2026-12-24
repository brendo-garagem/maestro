package app.maestro.cabine.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.maestro.cabine.R
import app.maestro.cabine.data.Playlist
import app.maestro.cabine.data.Track
import app.maestro.cabine.play.Session
import kotlinx.coroutines.flow.collectLatest
import java.time.LocalDate
import java.time.format.DateTimeFormatter

private val TABS = listOf(R.drawable.ic_home to "Início", R.drawable.ic_search to "Buscar", R.drawable.ic_library to "Biblioteca")

private class Menu(val track: Track, val playlist: Playlist?)
private class Naming(val initial: String, val tracks: List<Track>)

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun MaestroScreen(session: Session) {
    var tab by remember { mutableIntStateOf(0) }
    val pages = remember { mutableStateListOf<Page>() }
    var player by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf<Menu?>(null) }
    var naming by remember { mutableStateOf<Naming?>(null) }
    var deleting by remember { mutableStateOf<Playlist?>(null) }
    val search = remember { SearchState() }
    val scrolls = rememberSaveableStateHolder()
    val snackbar = remember { SnackbarHostState() }
    val nav = remember { Navigation({ pages += it }, { t, p -> menu = Menu(t, p) }, { player = true }) }

    LaunchedEffect(Unit) {
        session.notices.collectLatest { snackbar.showSnackbar(it) }
    }
    BackHandler(tab != 0) { tab = 0 }
    BackHandler(pages.isNotEmpty()) { pages.removeAt(pages.lastIndex) }
    BackHandler(player) { player = false }

    Box(Modifier.fillMaxSize().background(Cabine.Fundo)) {
        Column(Modifier.fillMaxSize().imePadding()) {
            Box(Modifier.weight(1f).statusBarsPadding()) {
                val page = pages.lastOrNull()
                scrolls.SaveableStateProvider(if (page == null) "aba$tab" else "pagina${pages.size}") {
                    when {
                        page != null -> ListScreen(session, page, nav, { pages.removeAt(pages.lastIndex) }) { deleting = it }
                        tab == 0 -> HomeScreen(session, nav)
                        tab == 1 -> SearchScreen(session, search, nav)
                        else -> LibraryScreen(session, nav) { naming = Naming("", emptyList()) }
                    }
                }
            }
            session.current?.let { MiniPlayer(session, it) { player = true } }
            // Com o teclado aberto, o espaço é todo da busca.
            if (!WindowInsets.isImeVisible) Row(Modifier.fillMaxWidth().background(Cabine.Painel).navigationBarsPadding()) {
                TABS.forEachIndexed { i, (icon, name) ->
                    val on = i == tab
                    Column(Modifier.weight(1f).selectable(on, role = Role.Tab) { pages.clear(); tab = i }.padding(vertical = 10.dp),
                        Arrangement.spacedBy(4.dp), Alignment.CenterHorizontally) {
                        Glyph(icon, null, tint = if (on) Cabine.Sinal else Cabine.Mudo)
                        Body(name, color = if (on) Cabine.Papel else Cabine.Mudo, size = 11.sp, weight = FontWeight.Bold)
                    }
                }
            }
        }
        AnimatedVisibility(player && session.current != null, enter = slideInVertically(tween(260, easing = Cabine.Movimento)) { it },
            exit = slideOutVertically(tween(Cabine.TEMPO, easing = Cabine.Movimento)) { it }) {
            FullPlayer(session, nav, {
                naming = Naming("Set de " + LocalDate.now().format(DateTimeFormatter.ofPattern("dd/MM")),
                    if (session.djActive) session.djSet() else session.queue)
            }) { player = false }
        }
        SnackbarHost(snackbar, Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(bottom = if (player) 16.dp else 132.dp)) {
            Snackbar(it, containerColor = Cabine.Papel, contentColor = Cabine.Tinta)
        }
    }

    menu?.let { TrackMenu(session, it, { menu = null }) { naming = Naming("", listOf(it.track)) } }
    naming?.let { ask ->
        var name by remember(ask) { mutableStateOf(ask.initial) }
        AlertDialog({ naming = null }, title = { Text("Nome da lista") },
            text = { OutlinedTextField(name, { name = it }, singleLine = true) },
            confirmButton = { TextButton({ session.createPlaylist(name.trim(), ask.tracks); naming = null }, enabled = name.isNotBlank()) { Text("Salvar") } },
            dismissButton = { TextButton({ naming = null }) { Text("Cancelar") } })
    }
    deleting?.let { list ->
        AlertDialog({ deleting = null }, title = { Text("Apagar “${list.name}”?") }, text = { Text("As músicas continuam no histórico e nas curtidas.") },
            confirmButton = { TextButton({ pages.clear(); session.deletePlaylist(list.id); deleting = null }) { Text("Apagar", color = Cabine.Perigo) } },
            dismissButton = { TextButton({ deleting = null }) { Text("Cancelar") } })
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TrackMenu(session: Session, menu: Menu, onClose: () -> Unit, onNew: () -> Unit) {
    val track = menu.track
    val playlists = remember { session.store.playlists() }
    @Composable
    fun Option(icon: Int, text: String, act: () -> Unit) =
        Row(Modifier.fillMaxWidth().clickable { act(); onClose() }.padding(horizontal = 24.dp, vertical = 14.dp),
            Arrangement.spacedBy(16.dp), Alignment.CenterVertically) { Glyph(icon, null, size = 20.dp); Body(text, size = 16.sp) }
    ModalBottomSheet(onClose, containerColor = Cabine.Painel) {
        Column(Modifier.padding(horizontal = 24.dp, vertical = 4.dp)) {
            Title(track.title, size = 22.sp)
            Body(track.artistNames, color = Cabine.Mudo)
        }
        LazyColumn(Modifier.heightIn(max = 460.dp).navigationBarsPadding()) {
            item { Option(R.drawable.ic_dj, "Tocar e deixar com o DJ") { session.playTrack(track) } }
            item { Option(R.drawable.ic_next, "Tocar em seguida") { session.playNext(track) } }
            item { Option(R.drawable.ic_queue, "Adicionar à fila") { session.enqueue(track) } }
            menu.playlist?.let { list -> item { Option(R.drawable.ic_trash, "Tirar desta lista") { session.removeFromPlaylist(list.id, track) } } }
            item { Kicker("Guardar em", Modifier.padding(start = 24.dp, top = 12.dp, bottom = 4.dp)) }
            item { Option(R.drawable.ic_add, "Nova lista", onNew) }
            items(playlists, key = { it.id }) { list ->
                Option(R.drawable.ic_library, list.name) {
                    session.addToPlaylist(list.id, listOf(track))
                    session.notify("Guardada em “${list.name}”")
                }
            }
        }
    }
}
