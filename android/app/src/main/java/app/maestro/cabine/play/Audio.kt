package app.maestro.cabine.play

import android.content.Context
import android.net.Uri
import androidx.annotation.OptIn
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.util.UnstableApi
import androidx.media3.database.StandaloneDatabaseProvider
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.ResolvingDataSource
import androidx.media3.datasource.cache.CacheDataSource
import androidx.media3.datasource.cache.LeastRecentlyUsedCacheEvictor
import androidx.media3.datasource.cache.SimpleCache
import androidx.media3.exoplayer.DefaultLoadControl
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.exoplayer.upstream.DefaultLoadErrorHandlingPolicy
import androidx.media3.exoplayer.upstream.LoadErrorHandlingPolicy
import app.maestro.cabine.data.Resolver
import app.maestro.cabine.data.USER_AGENT
import org.schabi.newpipe.extractor.exceptions.ContentNotAvailableException
import org.schabi.newpipe.extractor.exceptions.ReCaptchaException
import org.schabi.newpipe.extractor.exceptions.SignInConfirmNotBotException
import java.io.File
import java.io.IOException

private const val SCHEME = "maestro"
private const val CACHE_BYTES = 400L * 1024 * 1024

fun trackUri(videoId: String): Uri = Uri.Builder().scheme(SCHEME).authority("faixa").appendPath(videoId).build()

/** O YouTube recusou entregar o endereço do áudio: insistir na hora não adianta. */
class ResolveException(cause: Exception) : IOException(cause.message, cause) {
    val blocked = cause is SignInConfirmNotBotException || cause is ReCaptchaException
    val unavailable = !blocked && cause is ContentNotAvailableException
}

@OptIn(UnstableApi::class)
class Audio(context: Context) {
    /** O que já tocou fica guardado (até 400 MB): repetir uma música não gasta internet. */
    private val cache = SimpleCache(File(context.cacheDir, "audio"), LeastRecentlyUsedCacheEvictor(CACHE_BYTES), StandaloneDatabaseProvider(context))

    // O endereço do áudio vale por poucas horas, então só é pedido na hora de baixar a faixa.
    private val network = ResolvingDataSource.Factory(DefaultHttpDataSource.Factory().setUserAgent(USER_AGENT)) { spec ->
        val url = try {
            if (spec.uri.scheme == SCHEME) Resolver.playlist(spec.uri.lastPathSegment!!) else Resolver.renew(spec.uri.toString())
        } catch (e: IOException) {
            throw e
        } catch (e: Exception) {
            throw ResolveException(e)
        }
        spec.withUri(Uri.parse(url))
    }

    private val sources = CacheDataSource.Factory()
        .setCache(cache)
        .setUpstreamDataSourceFactory(network)
        .setCacheKeyFactory { if (it.uri.scheme == SCHEME) it.uri.lastPathSegment!! else Resolver.cacheKey(it.uri.toString()) }
        .setFlags(CacheDataSource.FLAG_IGNORE_CACHE_ON_ERROR)

    private val errors = object : DefaultLoadErrorHandlingPolicy() {
        override fun getRetryDelayMsFor(info: LoadErrorHandlingPolicy.LoadErrorInfo): Long =
            if (info.exception.causes().any { it is ResolveException }) C.TIME_UNSET else super.getRetryDelayMsFor(info)
    }

    val player: ExoPlayer = ExoPlayer.Builder(context)
        .setMediaSourceFactory(DefaultMediaSourceFactory(context).setDataSourceFactory(sources).setLoadErrorHandlingPolicy(errors))
        // Baixa até 5 minutos adiante, o que cobre trechos sem sinal na rua.
        .setLoadControl(DefaultLoadControl.Builder().setBufferDurationsMs(180_000, 300_000, 1_500, 3_000).build())
        // Pausa em ligações e quando outro app toca; abaixa em avisos curtos.
        .setAudioAttributes(AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(), true)
        .setHandleAudioBecomingNoisy(true)
        // Mantém processador e rede acordados com a tela apagada.
        .setWakeMode(C.WAKE_MODE_NETWORK)
        .build()

    /** Esquece a lista de pedaços da faixa; os pedaços já baixados continuam valendo. */
    fun discard(videoId: String) {
        Resolver.forget(videoId)
        cache.removeResource(videoId)
    }
}

fun Throwable.causes(): Sequence<Throwable> = generateSequence(this) { it.cause }
