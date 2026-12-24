package app.maestro.cabine.ui

import androidx.annotation.DrawableRes
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.setProgress
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.maestro.cabine.R
import app.maestro.cabine.data.Mix
import app.maestro.cabine.data.Track
import app.maestro.cabine.data.clock
import coil3.compose.AsyncImage
import kotlinx.coroutines.delay
import kotlin.math.PI
import kotlin.math.sin
import kotlin.random.Random

@Composable
fun Glyph(@DrawableRes icon: Int, description: String?, modifier: Modifier = Modifier, size: Dp = 22.dp, tint: Color = Cabine.Papel) =
    Icon(painterResource(icon), description, modifier.size(size), tint)

/** Botão só de ícone, com 48 dp de área de toque. */
@Composable
fun IconAction(@DrawableRes icon: Int, description: String, modifier: Modifier = Modifier, size: Dp = 22.dp,
               tint: Color = Cabine.Papel, onClick: () -> Unit) =
    Box(modifier.size(48.dp).clip(RoundedCornerShape(12.dp)).clickable(onClickLabel = description, onClick = onClick), Alignment.Center) {
        Glyph(icon, description, size = size, tint = tint)
    }

@Composable
fun Action(text: String, @DrawableRes icon: Int?, modifier: Modifier = Modifier, primary: Boolean = false, onClick: () -> Unit) {
    val shape = RoundedCornerShape(12.dp)
    val ink = if (primary) Cabine.Tinta else Cabine.Papel
    Row(
        modifier.height(48.dp).clip(shape)
            .then(if (primary) Modifier.background(Cabine.Sinal) else Modifier.border(1.dp, Cabine.Trilho, shape))
            .clickable(onClick = onClick).padding(horizontal = 16.dp),
        Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally), Alignment.CenterVertically,
    ) {
        icon?.let { Glyph(it, null, size = 18.dp, tint = ink) }
        Body(text, color = ink, weight = FontWeight.Bold)
    }
}

@Composable
fun PlayButton(playing: Boolean, size: Dp = 48.dp, onClick: () -> Unit) =
    Box(Modifier.size(size).clip(RoundedCornerShape(size / 4)).background(Cabine.Sinal).clickable(onClick = onClick), Alignment.Center) {
        Glyph(if (playing) R.drawable.ic_pause else R.drawable.ic_play, if (playing) "Pausar" else "Tocar", size = size * .42f, tint = Cabine.Tinta)
    }

@Composable
fun Cover(url: String?, modifier: Modifier = Modifier, radius: Dp = 8.dp) =
    Box(modifier.clip(RoundedCornerShape(radius)).background(Cabine.Painel2), Alignment.Center) {
        if (url == null) Glyph(R.drawable.ic_library, null, tint = Cabine.Trilho)
        else {
            // Capa pedida sem sinal: tenta de novo enquanto estiver na tela.
            var attempt by remember(url) { mutableIntStateOf(0) }
            var failed by remember(url) { mutableStateOf(false) }
            LaunchedEffect(failed) { if (failed) { delay(8_000); failed = false; attempt++ } }
            key(attempt) { AsyncImage(url, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop, onError = { failed = true }) }
        }
    }

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun TrackRow(track: Track, current: Boolean = false, number: Int? = null, lead: String? = null, note: String? = null,
             onMenu: (() -> Unit)? = null, trailing: (@Composable () -> Unit)? = null, onClick: () -> Unit) =
    Row(
        Modifier.fillMaxWidth().combinedClickable(onLongClick = onMenu, onClick = onClick).padding(start = 20.dp, end = 8.dp, top = 6.dp, bottom = 6.dp),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        number?.let { Body("$it", Modifier.width(22.dp), if (current) Cabine.Sinal else Cabine.Mudo, 13.sp, FontWeight.Bold) }
        lead?.let { Body(it, Modifier.width(56.dp), Cabine.Mudo, 12.sp, FontWeight.Bold) }
        Cover(track.cover(120), Modifier.size(48.dp))
        Column(Modifier.weight(1f)) {
            Body(track.title, color = if (current) Cabine.Sinal else Cabine.Papel, weight = FontWeight.Medium)
            Body(listOfNotNull(track.artistNames, track.duration?.let(::clock)).joinToString(" · "), color = Cabine.Mudo, size = 13.sp)
            note?.let { Body(it, color = Cabine.Sinal, size = 12.sp) }
        }
        trailing?.invoke()
        onMenu?.let { IconAction(R.drawable.ic_more, "Opções de ${track.title}", size = 18.dp, tint = Cabine.Mudo, onClick = it) }
    }

/** Caixote de discos: três capas em leque, como na versão para Linux. */
@Composable
fun Crate(mix: Mix, modifier: Modifier = Modifier, onPlay: () -> Unit, onOpen: () -> Unit) =
    Column(modifier.clip(RoundedCornerShape(16.dp)).background(Cabine.Painel).clickable(onClick = onOpen).padding(12.dp)) {
        Box(Modifier.fillMaxWidth().aspectRatio(1f)) {
            val covers = mix.tracks.mapNotNull { it.cover(300) }.distinct().take(3)
            covers.withIndex().reversed().forEach { (i, url) ->
                Cover(url, Modifier.fillMaxSize(.78f).align(listOf(Alignment.BottomStart, Alignment.Center, Alignment.TopEnd)[i])
                    .rotate(listOf(-3f, 3f, 8f)[i]), 10.dp)
            }
            Box(Modifier.align(Alignment.BottomEnd)) { PlayButton(false, onClick = onPlay) }
        }
        Spacer(Modifier.height(12.dp))
        Title(mix.title, size = 19.sp, maxLines = 2)
        Body(mix.subtitle, color = Cabine.Mudo, size = 12.sp, maxLines = 2)
    }

private const val BARS = 64

/** Onda da faixa: a forma sai do código da música, então é sempre a mesma. Toque ou arraste para avançar. */
@Composable
fun Waveform(videoId: String, progress: () -> Float, onSeek: (Float) -> Unit, modifier: Modifier = Modifier) {
    val bars = remember(videoId) {
        val random = Random(videoId.hashCode())
        List(BARS) { i -> (.25f + .75f * random.nextFloat()) * (.35f + .65f * sin(PI * (i + .5) / BARS).toFloat()) }
    }
    var drag by remember { mutableStateOf<Float?>(null) }
    val seek by rememberUpdatedState(onSeek)
    Canvas(
        modifier.fillMaxWidth().height(56.dp)
            .semantics {
                contentDescription = "Posição da música"
                progressBarRangeInfo = ProgressBarRangeInfo(progress(), 0f..1f)
                setProgress { seek(it); true }
            }
            .pointerInput(Unit) { detectTapGestures { seek(it.x / size.width) } }
            .pointerInput(Unit) {
                detectHorizontalDragGestures(
                    onDragStart = { drag = it.x / size.width },
                    onDragEnd = { drag?.let(seek); drag = null },
                    onDragCancel = { drag = null },
                ) { change, _ -> drag = (change.position.x / size.width).coerceIn(0f, 1f) }
            },
    ) {
        val at = drag ?: progress()
        val step = size.width / BARS
        bars.forEachIndexed { i, h ->
            val tall = (size.height * h).coerceAtLeast(4f)
            drawRoundRect(if ((i + .5f) / BARS <= at) Cabine.Sinal else Cabine.Trilho,
                Offset(i * step + step * .2f, (size.height - tall) / 2), Size(step * .6f, tall), CornerRadius(step * .3f))
        }
    }
}

private fun hint(value: Float) = when {
    value < .2f -> "Só o que você já curte"
    value < .45f -> "Equilibrado: conhecidas com novidades"
    value < .75f -> "Mais novidades que conhecidas"
    else -> "Quase tudo novo"
}

/** O fader da mesa: o quanto o DJ arrisca. */
@Composable
fun DiscoveryFader(value: Float, onChange: (Float) -> Unit, modifier: Modifier = Modifier) {
    var at by remember(value) { mutableFloatStateOf(value) }
    val change by rememberUpdatedState(onChange)
    Column(modifier) {
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween) { Kicker("Familiar"); Kicker("Descobertas") }
        Canvas(
            Modifier.fillMaxWidth().height(48.dp)
                .semantics {
                    contentDescription = "Quanto o DJ arrisca: ${hint(at)}"
                    progressBarRangeInfo = ProgressBarRangeInfo(at, 0f..1f)
                    setProgress { change(it); true }
                }
                .pointerInput(Unit) { detectTapGestures { at = (it.x / size.width).coerceIn(0f, 1f); change(at) } }
                .pointerInput(Unit) {
                    detectHorizontalDragGestures(onDragEnd = { change(at) }) { c, _ -> at = (c.position.x / size.width).coerceIn(0f, 1f) }
                },
        ) {
            val knob = Size(16.dp.toPx(), 28.dp.toPx())
            val x = at * (size.width - knob.width)
            val line = 4.dp.toPx()
            drawRoundRect(Cabine.Trilho, Offset(0f, center.y - line / 2), Size(size.width, line), CornerRadius(line))
            drawRoundRect(Cabine.Sinal, Offset(0f, center.y - line / 2), Size(x + knob.width / 2, line), CornerRadius(line))
            drawRoundRect(Cabine.Papel, Offset(x, center.y - knob.height / 2), knob, CornerRadius(5.dp.toPx()))
            drawRect(Cabine.Tinta, Offset(x + knob.width / 2 - 1.dp.toPx(), center.y - 8.dp.toPx()), Size(2.dp.toPx(), 16.dp.toPx()))
        }
        Body(hint(at), color = Cabine.Mudo, size = 13.sp)
    }
}

@Composable
fun Empty(text: String, modifier: Modifier = Modifier) =
    Body(text, modifier.padding(horizontal = 20.dp, vertical = 24.dp), Cabine.Mudo, maxLines = 6)
