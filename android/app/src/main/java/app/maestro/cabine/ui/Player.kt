package app.maestro.cabine.ui

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.text.font.FontWeight
import app.maestro.cabine.R
import app.maestro.cabine.data.Track
import app.maestro.cabine.data.clock
import app.maestro.cabine.play.Session
import kotlinx.coroutines.delay

/** Posição atual em ms, relida enquanto a tela está visível. */
@Composable
private fun position(session: Session): State<Long> =
    produceState(session.positionMs(), session.current?.videoId, session.playing) {
        while (true) {
            value = session.positionMs()
            delay(if (session.playing) 250 else 1000)
        }
    }

private fun Session.fraction(position: Long) = durationMs().let { if (it > 0) (position.toFloat() / it).coerceIn(0f, 1f) else 0f }

@Composable
fun MiniPlayer(session: Session, track: Track, onOpen: () -> Unit) {
    val at by position(session)
    Row(
        Modifier.fillMaxWidth().background(Cabine.Painel2).clickable(onClickLabel = "Abrir o player", onClick = onOpen)
            .drawBehind { drawRect(Cabine.Sinal, size = Size(size.width * session.fraction(at), 2.dp.toPx())) }
            .padding(start = 12.dp, end = 4.dp, top = 10.dp, bottom = 8.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        Cover(track.cover(120), Modifier.size(44.dp))
        Column(Modifier.weight(1f)) {
            Body(track.title, weight = FontWeight.Medium)
            Body(track.artistNames, color = Cabine.Mudo, size = 13.sp)
        }
        PlayButton(session.playing, 44.dp) { session.toggle() }
        IconAction(R.drawable.ic_next, "Próxima") { session.next() }
    }
}

@Composable
fun FullPlayer(session: Session, nav: Navigation, onSave: () -> Unit, onClose: () -> Unit) {
    val track = session.current ?: return
    val at by position(session)
    LazyColumn(Modifier.fillMaxSize().background(Cabine.Fundo).pointerInput(Unit) {}.statusBarsPadding(),
        contentPadding = WindowInsets.navigationBars.asPaddingValues()) {
        item {
            Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                IconAction(R.drawable.ic_close, "Fechar o player", onClick = onClose)
                OnAir(session, Modifier.weight(1f, false))
                IconAction(R.drawable.ic_more, "Opções") { nav.menu(track, null) }
            }
        }
        item {
            Column(Modifier.fillMaxWidth().padding(horizontal = 24.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                AnimatedContent(track.cover(720), Modifier.widthIn(max = 380.dp).padding(vertical = 12.dp), label = "capa",
                    transitionSpec = { fadeIn(tween(Cabine.TEMPO)) togetherWith fadeOut(tween(Cabine.TEMPO)) }) {
                    Cover(it, Modifier.fillMaxWidth().aspectRatio(1f), 18.dp)
                }
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Title(track.title, size = 34.sp, maxLines = 2)
                        Body(track.artistNames, color = Cabine.Mudo, size = 16.sp)
                        track.reason?.let { Body(it, color = Cabine.Sinal, size = 13.sp) }
                    }
                }
                Waveform(track.videoId, { session.fraction(at) }, session::seekTo, Modifier.padding(top = 12.dp))
                Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) {
                    Body(clock((at / 1000).toInt()), color = Cabine.Mudo, size = 12.sp)
                    Body(clock((session.durationMs() / 1000).toInt()), color = Cabine.Mudo, size = 12.sp)
                }
                Row(Modifier.fillMaxWidth().padding(vertical = 12.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                    IconAction(R.drawable.ic_ban, "Não curti", tint = Cabine.Mudo) { session.rate(-1) }
                    IconAction(R.drawable.ic_prev, "Anterior", size = 28.dp) { session.previous() }
                    Box(contentAlignment = Alignment.Center) {
                        PlayButton(session.playing, 72.dp) { session.toggle() }
                        if (session.loading) CircularProgressIndicator(Modifier.size(84.dp), strokeWidth = 2.dp)
                    }
                    IconAction(R.drawable.ic_next, "Próxima", size = 28.dp) { session.next() }
                    val liked = session.rating > 0
                    IconAction(if (liked) R.drawable.ic_heart_filled else R.drawable.ic_heart, "Curti",
                        tint = if (liked) Cabine.Sinal else Cabine.Papel) { session.rate(1) }
                }
            }
        }
        item {
            Column(Modifier.padding(horizontal = 20.dp, vertical = 8.dp).clip(RoundedCornerShape(16.dp)).background(Cabine.Painel).padding(16.dp)) {
                DiscoveryFader(session.discovery, session::changeDiscovery)
            }
        }
        item {
            Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 12.dp, top = 12.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                Column {
                    Title("Setlist", size = 26.sp)
                    Kicker(if (session.djThinking) "O DJ está escolhendo…" else if (session.djActive) "Escolhidas pelo DJ" else session.source ?: "A seguir")
                }
                IconAction(R.drawable.ic_save, "Guardar como lista", onClick = onSave)
            }
        }
        val first = session.index + 1
        // Quanto falta para cada uma: some quando a duração de alguma no caminho é desconhecida.
        var wait: Int? = ((session.durationMs() - at) / 1000).toInt().coerceAtLeast(0)
        val waits = session.upcoming.map { next -> wait.also { w -> wait = next.duration?.let { d -> w?.plus(d) } } }
        itemsIndexed(session.upcoming, key = { i, t -> "${first + i}-${t.videoId}" }) { i, next ->
            TrackRow(next, lead = waits[i]?.let { "em ${clock(it)}" } ?: "depois", note = next.reason,
                trailing = { IconAction(R.drawable.ic_close, "Tirar ${next.title}", size = 16.dp, tint = Cabine.Mudo) { session.removeAt(first + i) } }) {
                session.jumpTo(first + i)
            }
        }
        if (session.upcoming.isEmpty() && !session.djThinking) item { Empty("Quando esta acabar, o DJ escolhe a próxima.", Modifier.height(96.dp)) }
    }
}
