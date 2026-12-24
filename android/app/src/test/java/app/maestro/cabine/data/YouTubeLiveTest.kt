package app.maestro.cabine.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.net.HttpURLConnection
import java.net.URL

/** Fala com o YouTube de verdade; só roda com MAESTRO_REDE=1. */
class YouTubeLiveTest {
    private fun net() = assumeTrue(System.getenv("MAESTRO_REDE") == "1")

    @Test fun busca() {
        net()
        val songs = Catalog.searchSongs("djavan oceano")
        songs.take(4).forEach { println("BUSCA $it") }
        assertTrue(songs.size > 5 && songs.all { it.artists.isNotEmpty() } && songs.first().duration != null)
        val artist = Catalog.searchArtists("djavan").first().also { println("ARTISTA $it") }
        val tracks = Catalog.artistSongs(artist.id).also { println("DO ARTISTA ${it.size} ${it.firstOrNull()}") }
        assertTrue(tracks.size > 10)
    }

    @Test fun relacionadas() {
        net()
        val tracks = Catalog.related("ZgzX1h2lO6A")
        println("RELACIONADAS ${tracks.size} ${tracks.take(2)}")
        assertTrue(tracks.size > 10 && tracks.first().duration != null)
        println("EM ALTA ${Catalog.topArtists().also { assertTrue(it.isNotEmpty()) }.take(3)}")
    }

    @Test fun audio() {
        net()
        val list = URL(Resolver.playlist("vBSoY99Gqgk")).readText().lines().filter { it.startsWith("http") }
        assertTrue(list.size > 10)
        for (segment in listOf(list.first(), list[list.size / 2], list.last())) {
            assertEquals(200, (URL(segment).openConnection() as HttpURLConnection).responseCode)
            assertEquals(segment, Resolver.renew(segment))
        }
        assertEquals("vBSoY99Gqgk/7000", Resolver.cacheKey(list[1]))
        // Um endereço vencido vira o atual do mesmo trecho.
        assertEquals(list[1], Resolver.renew(list[1].replace(Regex("expire/\\d+"), "expire/1000000000")))
    }
}
