package app.maestro.cabine.data

import com.grack.nanojson.JsonArray
import com.grack.nanojson.JsonObject
import com.grack.nanojson.JsonParser
import com.grack.nanojson.JsonWriter
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/**
 * Catálogo do YouTube Music (busca, relacionadas, artistas) no formato do app.
 * Só metadados: o áudio vem do [Resolver]. Tudo aqui é bloqueante, chame fora da thread da interface.
 */
object Catalog {
    private const val BASE = "https://music.youtube.com/youtubei/v1/"
    private const val SONGS = "EgWKAQIIAWoMEA4QChADEAQQCRAF"
    private const val ARTISTS = "EgWKAQIgAWoMEA4QChADEAQQCRAF"
    private val DURATION = Regex("^(\\d+:)?\\d{1,2}:\\d{2}$")

    fun searchSongs(query: String): List<Track> =
        call("search", mapOf("query" to query, "params" to SONGS)).rows().mapNotNull(::rowTrack).distinctBy { it.videoId }

    fun searchArtists(query: String): List<ArtistCard> =
        call("search", mapOf("query" to query, "params" to ARTISTS)).rows().mapNotNull(::rowArtist).distinctBy { it.id }

    /** "Rádio" do YouTube para uma faixa: candidatos para o nosso algoritmo. */
    fun related(videoId: String): List<Track> =
        call("next", mapOf("videoId" to videoId, "playlistId" to "RDAMVM$videoId", "params" to "wAEB", "isAudioOnly" to true))
            .findAll("playlistPanelVideoRenderer").mapNotNull(::panelTrack)
            .filter { it.videoId != videoId }.distinctBy { it.videoId }

    fun artistSongs(artistId: String): List<Track> {
        val page = call("browse", mapOf("browseId" to artistId))
        val shelf = page.findAll("musicShelfRenderer").firstOrNull() ?: return emptyList()
        val short = shelf.rows().mapNotNull(::rowTrack)
        val more = shelf.getObject("bottomEndpoint")?.getObject("browseEndpoint")?.getString("browseId")
            ?: shelf.getObject("title")?.findAll("browseEndpoint")?.firstOrNull()?.getString("browseId")
        val full = more?.let { runCatching { call("browse", mapOf("browseId" to it)).rows().mapNotNull(::rowTrack) }.getOrNull() }
        return (full?.takeIf { it.isNotEmpty() } ?: short).distinctBy { it.videoId }
    }

    fun topArtists(): List<ArtistCard> =
        call("browse", mapOf("browseId" to "FEmusic_charts", "formData" to mapOf("selectedValues" to listOf("BR"))))
            .rows().mapNotNull(::rowArtist).distinctBy { it.id }.take(12)

    // --- leitura das respostas ------------------------------------------------

    private fun JsonObject.rows() = findAll("musicResponsiveListItemRenderer")

    private fun rowTrack(row: JsonObject): Track? {
        val id = row.getObject("playlistItemData")?.getString("videoId")
            ?: row.findAll("watchEndpoint").firstOrNull()?.getString("videoId") ?: return null
        val columns = row.getArray("flexColumns") ?: return null
        val title = columns.runs(0).firstOrNull()?.getString("text") ?: return null
        val rest = (1 until columns.size).flatMap { columns.runs(it) }
        val fixed = row.getArray("fixedColumns")?.runs(0).orEmpty()
        return track(id, title, rest + fixed, row.thumb())
    }

    private fun panelTrack(item: JsonObject): Track? {
        val id = item.getString("videoId") ?: return null
        val title = item.text("title") ?: return null
        val byline = item.getObject("longBylineText")?.getArray("runs").objects()
        val length = item.getObject("lengthText")?.getArray("runs").objects()
        return track(id, title, byline + length, item.thumb())
    }

    private fun track(id: String, title: String, runs: List<JsonObject>, thumb: String?): Track {
        val artists = mutableListOf<Artist>()
        var album: String? = null
        var duration: Int? = null
        for (run in runs) {
            val text = run.getString("text")?.trim().orEmpty()
            val browse = run.getObject("navigationEndpoint")?.getObject("browseEndpoint")?.getString("browseId")
            when {
                browse?.startsWith("UC") == true -> artists += Artist(text, browse)
                browse?.startsWith("MPRE") == true -> album = text
                DURATION.matches(text) -> duration = text.split(":").fold(0) { acc, part -> acc * 60 + part.toInt() }
            }
        }
        if (artists.isEmpty()) {
            // Artista sem página própria: é o primeiro texto da linha de detalhes.
            runs.firstOrNull { it.getString("text")?.any(Char::isLetter) == true }
                ?.let { artists += Artist(it.getString("text").trim(), null) }
        }
        return Track(id, title, artists, album, duration, thumb)
    }

    private fun rowArtist(row: JsonObject): ArtistCard? {
        val id = row.getObject("navigationEndpoint")?.getObject("browseEndpoint")?.getString("browseId")
            ?.takeIf { it.startsWith("UC") } ?: return null
        val name = row.getArray("flexColumns")?.runs(0)?.firstOrNull()?.getString("text") ?: return null
        return ArtistCard(id, name, row.thumb())
    }

    private fun JsonArray.runs(index: Int): List<JsonObject> =
        getObject(index)?.values?.firstOrNull().let { it as? JsonObject }?.getObject("text")?.getArray("runs").objects()

    private fun JsonObject.text(key: String) = getObject(key)?.getArray("runs").objects().firstOrNull()?.getString("text")

    private fun JsonObject.thumb(): String? =
        findAll("thumbnail").firstNotNullOfOrNull { it.getArray("thumbnails").objects().lastOrNull()?.getString("url") }

    private fun JsonArray?.objects(): List<JsonObject> = this?.filterIsInstance<JsonObject>().orEmpty()

    /** Todos os objetos guardados na chave [key], em qualquer profundidade e na ordem da página. */
    private fun JsonObject.findAll(key: String): List<JsonObject> {
        val found = mutableListOf<JsonObject>()
        fun walk(node: Any?) {
            when (node) {
                is JsonObject -> node.forEach { (k, v) -> if (k == key && v is JsonObject) found += v; walk(v) }
                is JsonArray -> node.forEach(::walk)
            }
        }
        walk(this)
        return found
    }

    private fun call(endpoint: String, params: Map<String, Any>): JsonObject {
        val client = mapOf("clientName" to "WEB_REMIX", "clientVersion" to "1.20251201.01.00", "hl" to "pt", "gl" to "BR")
        val body = JsonWriter.string(mapOf("context" to mapOf("client" to client)) + params)
        val http = URL("$BASE$endpoint?prettyPrint=false").openConnection() as HttpURLConnection
        http.connectTimeout = 15_000
        http.readTimeout = 20_000
        http.requestMethod = "POST"
        http.doOutput = true
        http.setRequestProperty("Content-Type", "application/json")
        http.setRequestProperty("Origin", "https://music.youtube.com")
        http.setRequestProperty("User-Agent", USER_AGENT)
        try {
            http.outputStream.use { it.write(body.toByteArray()) }
            if (http.responseCode != 200) throw IOException("YouTube Music respondeu ${http.responseCode}")
            return http.inputStream.reader().use { JsonParser.`object`().from(it.readText()) }
        } finally {
            http.disconnect()
        }
    }
}

const val USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
