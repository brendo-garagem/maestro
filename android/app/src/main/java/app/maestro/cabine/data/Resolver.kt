package app.maestro.cabine.data

import org.schabi.newpipe.extractor.NewPipe
import org.schabi.newpipe.extractor.ServiceList
import org.schabi.newpipe.extractor.downloader.Downloader
import org.schabi.newpipe.extractor.downloader.Request
import org.schabi.newpipe.extractor.downloader.Response
import org.schabi.newpipe.extractor.exceptions.ReCaptchaException
import org.schabi.newpipe.extractor.localization.ContentCountry
import org.schabi.newpipe.extractor.localization.Localization
import org.schabi.newpipe.extractor.stream.StreamInfo
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap

/**
 * Descobre o endereço do áudio de uma faixa. Bloqueante.
 *
 * Usa a lista HLS só de áudio (AAC de 128 kbps em pedaços de 7 s). Os arquivos inteiros que o
 * YouTube também oferece são cortados com erro 403 depois de 1 MB em boa parte das vezes.
 */
object Resolver {
    private const val MARGIN = 10 * 60 * 1000L
    private val EXPIRE = Regex("expire[/=](\\d+)")
    private val BEGIN = Regex("/begin/(\\d+)/")
    private val HEX_ID = Regex("/id/([0-9a-f]{16})[./]")

    private val playlists = ConcurrentHashMap<String, String>()
    private val segments = ConcurrentHashMap<String, Map<String, String>>()

    init {
        NewPipe.init(HttpDownloader, Localization("pt", "BR"), ContentCountry("BR"))
    }

    /** Endereço da lista de pedaços de áudio da faixa. */
    fun playlist(videoId: String): String {
        playlists[videoId]?.takeIf(::fresh)?.let { return it }
        val info = StreamInfo.getInfo(ServiceList.YouTube, "https://www.youtube.com/watch?v=$videoId")
        val master = info.hlsUrl.takeUnless { it.isNullOrEmpty() } ?: throw IllegalStateException("Sem áudio disponível")
        // As versões vêm da menor para a maior qualidade.
        val url = read(master).lines().filter { "TYPE=AUDIO" in it }
            .mapNotNull { Regex("URI=\"([^\"]+)\"").find(it)?.groupValues?.get(1) }.lastOrNull()
            ?: throw IllegalStateException("Sem áudio disponível")
        segments.remove(videoId)
        playlists[videoId] = url
        return url
    }

    /** Os endereços valem por algumas horas: troca o de um pedaço vencido pelo atual. */
    fun renew(segment: String): String {
        if (fresh(segment)) return segment
        val videoId = videoIdOf(segment) ?: return segment
        val begin = BEGIN.find(segment)?.groupValues?.get(1) ?: return segment
        val playlist = playlist(videoId)
        val current = segments.getOrPut(videoId) {
            read(playlist).lines().filter { it.startsWith("http") }.associateBy { BEGIN.find(it)?.groupValues?.get(1).orEmpty() }
        }
        return current[begin] ?: segment
    }

    /** Nome do pedaço que não muda entre um endereço e outro, para o cache. */
    fun cacheKey(url: String): String {
        val begin = BEGIN.find(url)?.groupValues?.get(1)
        return videoIdOf(url)?.takeIf { begin != null }?.let { "$it/$begin" } ?: url
    }

    fun forget(videoId: String) {
        playlists.remove(videoId)
        segments.remove(videoId)
    }

    private fun fresh(url: String) =
        (EXPIRE.find(url)?.groupValues?.get(1)?.toLong() ?: 0) * 1000 - System.currentTimeMillis() > MARGIN

    /** O endereço traz o código da faixa em hexadecimal; é o mesmo código em outra base. */
    private fun videoIdOf(url: String) = HEX_ID.find(url)?.groupValues?.get(1)?.let { hex ->
        Base64.getUrlEncoder().withoutPadding().encodeToString(hex.chunked(2).map { it.toInt(16).toByte() }.toByteArray())
    }

    private fun read(url: String): String {
        val response = NewPipe.getDownloader().get(url)
        if (response.responseCode() != 200) throw IOException("O YouTube respondeu ${response.responseCode()}")
        return response.responseBody()
    }
}

private object HttpDownloader : Downloader() {
    override fun execute(request: Request): Response {
        val http = URL(request.url()).openConnection() as HttpURLConnection
        http.connectTimeout = 15_000
        http.readTimeout = 25_000
        http.requestMethod = request.httpMethod()
        http.setRequestProperty("User-Agent", USER_AGENT)
        request.headers().forEach { (name, values) ->
            http.setRequestProperty(name, values.joinToString(if (name.equals("Cookie", true)) "; " else ","))
        }
        try {
            request.dataToSend()?.let { data ->
                http.doOutput = true
                http.outputStream.use { it.write(data) }
            }
            val code = http.responseCode
            if (code == 429) throw ReCaptchaException("O YouTube pediu verificação", request.url())
            val body = (if (code >= 400) http.errorStream else http.inputStream)?.use { it.readBytes().decodeToString() }
            val headers = http.headerFields.filterKeys { it != null }
            return Response(code, http.responseMessage, headers, body.orEmpty(), http.url.toString())
        } finally {
            http.disconnect()
        }
    }
}
