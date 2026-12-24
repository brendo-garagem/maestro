package app.maestro.cabine.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

private fun song(id: String, artist: String) = Track(id, "Música $id", listOf(Artist(artist, "UC$artist")), duration = 200)

private class FakeStore : TasteStore {
    val saved = LinkedHashMap<String, Track>()
    val history = mutableListOf<Event>()
    val notes = mutableMapOf<String, Int>()
    override fun events() = history
    override fun ratings() = notes
    override fun liked() = tracks(notes.filterValues { it > 0 }.keys.toList())
    override fun tracks(ids: List<String>) = ids.mapNotNull(saved::get)
    override fun saveTracks(tracks: List<Track>) = tracks.forEach { saved[it.videoId] = it }
    override fun related(seed: String, maxAgeSeconds: Long): List<String>? = null
    override fun saveRelated(seed: String, ids: List<String>) = Unit
}

class RecommenderTest {
    private val now = System.currentTimeMillis() / 1000.0
    private val store = FakeStore()
    private val radio = (1..30).map { song("r$it", "A${it % 10}") }
    private val dj = Recommender(store) { radio }
    private val focus = song("foco", "Foco").also { store.saveTracks(listOf(it)) }

    @Test fun `dj nao repete, respeita limite por artista e marca as sugestoes`() {
        val picks = dj.dj(focus, setOf("r1", "r2"), 8, .3f)
        assertEquals(8, picks.size)
        assertTrue(picks.all { it.dj && it.reason != null && it.videoId !in setOf("r1", "r2", "foco") })
        assertTrue(picks.groupBy { it.artistKey }.values.all { it.size <= 2 })
        assertTrue(picks.zipWithNext().all { (a, b) -> a.artistKey != b.artistKey })
    }

    @Test fun `faixa banida ou pulada cedo duas vezes nao volta`() {
        store.notes["r3"] = -1
        repeat(2) { store.history += Event("r4", "skip", 5.0, now - 9e5) }
        val picks = dj.dj(focus, emptySet(), 30, .3f).map { it.videoId }
        assertFalse("r3" in picks || "r4" in picks)
    }

    @Test fun `curtir puxa o artista e descobertas empurra para o novo`() {
        store.saveTracks(radio)
        store.notes["r5"] = 1
        val familiar = dj.dj(focus, emptySet(), 6, 0f).map { it.videoId }
        val novo = dj.dj(focus, emptySet(), 6, 1f).map { it.videoId }
        assertTrue("r5" in familiar)
        assertFalse(familiar == novo)
    }

    @Test fun `sem historico nao ha mixes`() = assertTrue(dj.home().isEmpty())
}
