package app.maestro.cabine.data

data class Artist(val name: String, val id: String?)

data class Track(
    val videoId: String,
    val title: String,
    val artists: List<Artist> = emptyList(),
    val album: String? = null,
    val duration: Int? = null,
    val thumb: String? = null,
    /** Por que o DJ escolheu a faixa. */
    val reason: String? = null,
    /** Sugestão do DJ: pode ser trocada quando ele replaneja. */
    val dj: Boolean = false,
) {
    val artistNames: String
        get() = artists.joinToString(", ") { it.name }.ifEmpty { "Artista desconhecido" }

    val artistKey: String
        get() = artists.firstOrNull()?.let { it.id ?: it.name.lowercase() }.orEmpty()

    /** As capas do YouTube Music aceitam o tamanho na própria URL; pedimos só o necessário. */
    fun cover(size: Int): String? = thumbUrl(thumb, size)
}

data class ArtistCard(val id: String, val name: String, val thumb: String?)

private val THUMB_SIZE = Regex("=(w\\d+-h\\d+|s\\d+)[^/]*$")

fun thumbUrl(url: String?, size: Int): String? = when {
    url == null -> null
    "googleusercontent.com" in url -> THUMB_SIZE.replace(url, "=w$size-h$size-l90-rj")
    else -> url
}

fun clock(seconds: Int?): String {
    val s = seconds ?: return ""
    return if (s >= 3600) "%d:%02d:%02d".format(s / 3600, s / 60 % 60, s % 60) else "%d:%02d".format(s / 60, s % 60)
}
