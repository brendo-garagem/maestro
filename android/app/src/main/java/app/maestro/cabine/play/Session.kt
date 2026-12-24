package app.maestro.cabine.play

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.util.Log
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import app.maestro.cabine.data.ArtistCard
import app.maestro.cabine.data.Catalog
import app.maestro.cabine.data.DISCOVERY_DEFAULT
import app.maestro.cabine.data.EARLY_SKIP
import app.maestro.cabine.data.Mix
import app.maestro.cabine.data.Recommender
import app.maestro.cabine.data.Store
import app.maestro.cabine.data.Track
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException

private const val COMPLETE_RATIO = 0.8
private const val DJ_AHEAD = 8

/**
 * Fila, reprodução, DJ e registro do que foi ouvido. Vive com o processo e só é usada na thread
 * principal. A fila espelha a do player, então avançar pelo fone ou pela notificação passa pelo
 * mesmo caminho que avançar pela tela.
 *
 * Tocar uma lista segue a lista. Tocar uma música solta liga o DJ, que replaneja as próximas a
 * cada faixa. Quando uma lista acaba, o DJ assume.
 */
class Session(private val context: Context) {
    val store = Store(context)
    private val recommender = Recommender(store)
    private val audio = Audio(context)
    val player: Player get() = audio.player
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    // --- estado visto pela tela ---
    var queue by mutableStateOf(emptyList<Track>()); private set
    var index by mutableIntStateOf(-1); private set
    var playing by mutableStateOf(false); private set
    var loading by mutableStateOf(false); private set
    var source by mutableStateOf<String?>(null); private set
    var djActive by mutableStateOf(false); private set
    var djThinking by mutableStateOf(false); private set
    var rating by mutableIntStateOf(0); private set
    var discovery by mutableFloatStateOf(store.get("dj_discovery")?.toFloatOrNull() ?: DISCOVERY_DEFAULT); private set
    /** Muda quando curtidas, listas ou histórico mudam: as telas releem o banco. */
    var libraryVersion by mutableIntStateOf(0); private set
    var mixes by mutableStateOf<List<Mix>?>(null); private set
    var trending by mutableStateOf(emptyList<ArtistCard>()); private set
    var homeLoading by mutableStateOf(false); private set
    var homeFailed by mutableStateOf(false); private set
    val notices = MutableSharedFlow<String>(extraBufferCapacity = 4, onBufferOverflow = BufferOverflow.DROP_OLDEST)

    val current get() = queue.getOrNull(index)
    val upcoming get() = queue.drop(index + 1)

    private val djHistory = LinkedHashSet<String>()
    private var planning: Job? = null
    private var starting: Job? = null
    private var skippedEarly = false
    private var endedId: String? = null
    private val retries = HashMap<String, Int>()
    private var failures = 0

    init {
        restore()
        player.addListener(Events())
    }

    // --- fila -----------------------------------------------------------------

    fun playList(tracks: List<Track>, start: Int = 0, shuffle: Boolean = false, name: String? = null) {
        if (tracks.isEmpty()) return
        setDj(false, name)
        load(if (shuffle) tracks.shuffled() else tracks, if (shuffle) 0 else start)
    }

    fun playTrack(track: Track) {
        djHistory.clear()
        setDj(true)
        load(listOf(track.copy(dj = false)), 0)
    }

    /** Liga o DJ sem escolher nada: ele começa por uma música que você curte. */
    fun startDj() {
        if (starting?.isActive == true) return
        djThinking = true
        starting = scope.launch {
            val track = background { recommender.starter() }
            if (track != null) playTrack(track) else djFailed()
        }
    }

    fun playNext(track: Track) = insert(index + 1, track, "“${track.title}” toca em seguida")

    fun enqueue(track: Track) {
        // Entra antes das sugestões do DJ, que são replanejadas a cada faixa.
        val pos = queue.withIndex().firstOrNull { (i, t) -> i > index && t.dj }?.index ?: queue.size
        insert(pos, track, "“${track.title}” adicionada à fila")
    }

    private fun insert(pos: Int, track: Track, message: String) {
        if (current == null) return playTrack(track)
        store.saveTracks(listOf(track))
        val item = track.copy(dj = false, reason = null)
        queue = queue.toMutableList().apply { add(pos, item) }
        player.addMediaItem(pos, item.toMediaItem())
        notify(message)
        saveState()
    }

    fun removeAt(pos: Int) {
        if (pos <= index || pos >= queue.size) return
        queue = queue.toMutableList().apply { removeAt(pos) }
        player.removeMediaItem(pos)
        saveState()
    }

    fun jumpTo(pos: Int) {
        if (pos !in queue.indices) return
        player.seekToDefaultPosition(pos)
        resume()
    }

    fun toggle() = if (player.playWhenReady && player.playbackState != Player.STATE_IDLE) player.pause() else resume()

    fun next() = if (player.hasNextMediaItem()) { player.seekToNextMediaItem(); resume() } else djTakesOver()

    fun previous() = player.seekToPrevious()

    fun seekTo(fraction: Float) {
        val duration = durationMs()
        if (duration > 0) player.seekTo((duration * fraction.coerceIn(0f, 1f)).toLong())
    }

    fun positionMs() = player.currentPosition.coerceAtLeast(0)
    fun durationMs() = player.duration.takeIf { it != C.TIME_UNSET } ?: ((current?.duration ?: 0) * 1000L)

    fun rate(value: Int) {
        val track = current ?: return
        rating = if (rating == value) 0 else value
        store.setRating(track.videoId, rating)
        libraryVersion++
        if (rating < 0) {
            notify("Entendido, essa não toca mais")
            next()
        }
    }

    fun changeDiscovery(value: Float) {
        discovery = value.coerceIn(0f, 1f)
        store.put("dj_discovery", "$discovery")
        if (djActive) replan(fresh = true)
    }

    // --- biblioteca -----------------------------------------------------------

    fun createPlaylist(name: String, tracks: List<Track> = emptyList()): Long {
        val id = store.createPlaylist(name)
        addToPlaylist(id, tracks)
        notify("Lista “$name” salva")
        return id
    }

    fun addToPlaylist(id: Long, tracks: List<Track>) {
        store.saveTracks(tracks)
        tracks.forEach { store.addToPlaylist(id, it.videoId) }
        libraryVersion++
    }

    fun removeFromPlaylist(id: Long, track: Track) { store.removeFromPlaylist(id, track.videoId); libraryVersion++ }
    fun deletePlaylist(id: Long) { store.deletePlaylist(id); libraryVersion++ }

    /** O que o DJ tocou nesta sessão mais o que está planejado. */
    fun djSet(): List<Track> = (store.tracks(djHistory.toList()) + upcoming).distinctBy { it.videoId }

    fun refreshHome() {
        if (homeLoading) return
        homeLoading = true
        homeFailed = false
        scope.launch {
            val found = background { recommender.home() }
            if (found != null) mixes = found
            // Primeiro uso: sem gosto aprendido ainda, mostra quem está em alta.
            if (found.isNullOrEmpty() && trending.isEmpty()) trending = background { Catalog.topArtists() }.orEmpty()
            homeFailed = found == null || (found.isEmpty() && trending.isEmpty())
            homeLoading = false
        }
    }

    fun notify(message: String) { notices.tryEmit(message) }

    // --- internos -------------------------------------------------------------

    private fun load(tracks: List<Track>, start: Int) {
        starting?.cancel()
        store.saveTracks(tracks)
        queue = tracks
        index = start
        retries.clear()
        lastPlanned = null
        player.setMediaItems(tracks.map { it.toMediaItem() }, start, 0)
        resume()
        onTrack()
    }

    private fun resume() {
        if (player.playbackState == Player.STATE_IDLE) player.prepare()
        player.play()
    }

    private fun setDj(active: Boolean, name: String? = null) {
        planning?.cancel()
        djActive = active
        djThinking = false
        source = if (active) null else name
    }

    private var lastPlanned: String? = null

    private fun onTrack() {
        val track = current ?: return
        rating = store.rating(track.videoId)
        if (djActive && lastPlanned != track.videoId) {
            lastPlanned = track.videoId
            djHistory += track.videoId
            replan()
        }
        saveState()
    }

    private fun djTakesOver() {
        if (current == null) return
        setDj(true)
        replan(thenPlay = true)
    }

    private fun djFailed() {
        djThinking = false
        notify("O DJ não conseguiu escolher agora. Verifique a internet.")
    }

    /** Refaz as próximas do DJ a partir da faixa atual, mantendo o que você escolheu. */
    private fun replan(thenPlay: Boolean = false, fresh: Boolean = false) {
        val focus = current ?: return
        val keep = upcoming.filterNot { it.dj }.toMutableList()
        // A próxima, já baixando, fica, a menos que você tenha pulado cedo (mudou o clima).
        if (!skippedEarly && !thenPlay && !fresh) upcoming.firstOrNull { it.dj }?.let { keep += it }
        val exclude = queue.map { it.videoId }.toSet() + djHistory
        planning?.cancel()
        djThinking = true
        planning = scope.launch {
            val picks = background { recommender.dj(focus, exclude, DJ_AHEAD, discovery) }
            djThinking = false
            if (picks.isNullOrEmpty()) {
                if (thenPlay) djFailed()
                return@launch
            }
            // O que você pôs ou tirou da fila enquanto o DJ pensava continua valendo.
            val wanted = upcoming.filter { t -> !t.dj || keep.any { it.videoId == t.videoId } }
            setUpcoming(wanted + picks.take((DJ_AHEAD - wanted.size).coerceAtLeast(0)))
            if (thenPlay && player.hasNextMediaItem()) {
                player.seekToNextMediaItem()
                resume()
            }
        }
    }

    /** Troca as próximas sem mexer nas que continuam no lugar (a seguinte já pode estar baixada). */
    private fun setUpcoming(tracks: List<Track>) {
        val same = upcoming.zip(tracks).takeWhile { (a, b) -> a.videoId == b.videoId }.size
        val from = index + 1 + same
        if (from < player.mediaItemCount) player.removeMediaItems(from, player.mediaItemCount)
        player.addMediaItems(tracks.drop(same).map { it.toMediaItem() })
        queue = queue.take(index + 1) + tracks
        saveState()
    }

    private suspend fun <T> background(work: () -> T): T? = withContext(Dispatchers.IO) {
        try {
            work()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.w("Maestro", "falha em segundo plano", e)
            null
        }
    }

    private fun record(videoId: String, positionMs: Long, ended: Boolean) {
        val position = positionMs / 1000.0
        val duration = store.tracks(listOf(videoId)).firstOrNull()?.duration
        val complete = ended || (duration != null && duration > 0 && position / duration >= COMPLETE_RATIO)
        skippedEarly = !complete && position < EARLY_SKIP
        if (!complete && position <= 0) return
        store.addEvent(videoId, if (complete) "complete" else "skip", position)
        libraryVersion++
    }

    private inner class Events : Player.Listener {
        override fun onIsPlayingChanged(isPlaying: Boolean) {
            playing = isPlaying
            if (isPlaying) {
                failures = 0
                endedId = null
            } else saveState()
        }

        override fun onPlaybackStateChanged(state: Int) {
            loading = state == Player.STATE_BUFFERING
            if (state == Player.STATE_ENDED) current?.let {
                record(it.videoId, player.currentPosition, ended = true)
                endedId = it.videoId
                djTakesOver()
            }
        }

        override fun onPositionDiscontinuity(old: Player.PositionInfo, new: Player.PositionInfo, reason: Int) {
            val left = old.mediaItem?.mediaId ?: return
            val auto = reason == Player.DISCONTINUITY_REASON_AUTO_TRANSITION
            if (left == new.mediaItem?.mediaId && !auto) return
            if (left == endedId) endedId = null else record(left, old.positionMs, auto)
        }

        override fun onMediaItemTransition(item: MediaItem?, reason: Int) {
            if (reason == Player.MEDIA_ITEM_TRANSITION_REASON_PLAYLIST_CHANGED) return
            index = player.currentMediaItemIndex
            onTrack()
        }

        override fun onPlayerError(error: PlaybackException) = recover(error)
    }

    private fun recover(error: PlaybackException) {
        Log.w("Maestro", "falha ao tocar ${current?.videoId}", error)
        val track = current ?: return
        val causes = error.causes().toList()
        val resolve = causes.filterIsInstance<ResolveException>().firstOrNull()
        when {
            // Vale para a conexão inteira, não para a faixa: pular só faria mais pedidos.
            resolve?.blocked == true ->
                notify("O YouTube bloqueou esta conexão por enquanto. Troque entre Wi-Fi e dados móveis e toque de novo.")
            causes.any { it is UnknownHostException || it is ConnectException || it is SocketTimeoutException } ->
                resumeWhenOnline()
            resolve?.unavailable != true && retries.merge(track.videoId, 1, Int::plus)!! <= 2 -> {
                audio.discard(track.videoId)
                player.prepare()
            }
            ++failures >= 3 -> {
                failures = 0
                notify("Não foi possível tocar. Tente de novo daqui a pouco.")
            }
            else -> {
                notify("Essa faixa não pôde tocar, pulando…")
                next()
            }
        }
    }

    private var waitingNetwork = false

    /** Sem sinal: continua de onde parou assim que a internet voltar, a menos que você pause. */
    private fun resumeWhenOnline() {
        notify("Sem internet. A música volta quando a conexão voltar.")
        if (waitingNetwork) return
        waitingNetwork = true
        val network = context.getSystemService(ConnectivityManager::class.java)
        network.registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
            override fun onCapabilitiesChanged(net: Network, now: NetworkCapabilities) {
                if (!now.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) return
                network.unregisterNetworkCallback(this)
                scope.launch {
                    waitingNetwork = false
                    if (player.playWhenReady && player.playbackState == Player.STATE_IDLE) player.prepare()
                }
            }
        })
    }

    // --- retomar de onde parou ------------------------------------------------

    fun saveState() {
        if (queue.isEmpty()) return
        val items = JSONArray(queue.map { JSONObject().put("id", it.videoId).put("dj", it.dj).put("reason", it.reason ?: JSONObject.NULL) })
        store.put("session", JSONObject().put("items", items).put("index", index).put("position", positionMs())
            .put("dj", djActive).put("source", source ?: JSONObject.NULL).toString())
    }

    private fun restore() {
        val saved = store.get("session")?.let { runCatching { JSONObject(it) }.getOrNull() } ?: return
        val items = saved.getJSONArray("items").let { a -> List(a.length(), a::getJSONObject) }
        val tracks = store.tracks(items.map { it.getString("id") }).associateBy { it.videoId }
        if (items.isEmpty() || items.any { it.getString("id") !in tracks }) return
        queue = items.map {
            tracks.getValue(it.getString("id")).copy(dj = it.getBoolean("dj"), reason = if (it.isNull("reason")) null else it.getString("reason"))
        }
        index = saved.getInt("index").coerceIn(queue.indices)
        djActive = saved.getBoolean("dj")
        source = if (saved.isNull("source")) null else saved.getString("source")
        rating = store.rating(queue[index].videoId)
        lastPlanned = queue[index].videoId
        player.setMediaItems(queue.map { it.toMediaItem() }, index, saved.getLong("position"))
    }
}

private fun Track.toMediaItem() = MediaItem.Builder()
    .setMediaId(videoId)
    .setUri(trackUri(videoId))
    .setMimeType(MimeTypes.APPLICATION_M3U8)
    .setMediaMetadata(
        MediaMetadata.Builder().setTitle(title).setArtist(artistNames).setAlbumTitle(album)
            .setArtworkUri(cover(544)?.let(android.net.Uri::parse)).build())
    .build()
