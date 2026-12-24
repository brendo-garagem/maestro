package app.maestro.cabine.data

import kotlin.math.max
import kotlin.math.pow
import kotlin.math.tanh
import kotlin.random.Random

/*
 * Algoritmo de recomendação do Maestro, igual ao do app para Linux (maestro/recommender.py).
 *
 * O YouTube Music só fornece candidatos. Quem decide é o gosto aprendido aqui: ouvir até o fim
 * soma, pular cedo pesa contra, curtir pesa muito, "não curti" bane; tudo esfria com o tempo.
 */

private const val HALF_LIFE_DAYS = 30.0
private const val RELATED_MAX_AGE = 3 * 24 * 3600L
const val EARLY_SKIP = 30.0
const val DISCOVERY_DEFAULT = 0.3f

data class Mix(val title: String, val subtitle: String, val tracks: List<Track>)

class Taste(store: TasteStore) {
    private val now = System.currentTimeMillis() / 1000.0
    val track = HashMap<String, Double>()
    val artist = HashMap<String, Double>()
    private val lastPlayed = HashMap<String, Double>()
    private val earlySkips = HashMap<String, Int>()
    private val banned: Set<String>
    private val meta: Map<String, Track>

    init {
        val ratings = store.ratings()
        banned = ratings.filterValues { it < 0 }.keys
        for (e in store.events()) {
            val decay = 0.5.pow((now - e.at) / 86400 / HALF_LIFE_DAYS)
            val delta = when {
                e.kind == "complete" -> 1.0
                (e.position ?: 0.0) < EARLY_SKIP -> { earlySkips.merge(e.videoId, 1, Int::plus); -1.5 }
                else -> -0.3
            }
            track.merge(e.videoId, delta * decay, Double::plus)
            lastPlayed.merge(e.videoId, e.at, ::maxOf)
        }
        ratings.forEach { (id, value) -> track.merge(id, if (value > 0) 4.0 else -6.0, Double::plus) }
        meta = store.tracks(track.keys.toList()).associateBy { it.videoId }
        track.forEach { (id, score) -> meta[id]?.let { artist.merge(it.artistKey, score, Double::plus) } }
    }

    val isEmpty get() = track.values.none { it > 0 }

    fun hoursSince(id: String) = lastPlayed[id]?.let { (now - it) / 3600 }

    fun recencyPenalty(id: String): Double {
        val hours = hoursSince(id) ?: return 0.0
        return when {
            hours < 12 -> 3.0
            hours < 72 -> 0.8
            hours < 24 * 7 -> 0.3
            else -> 0.0
        }
    }

    fun excluded(t: Track) = t.videoId in banned || (earlySkips[t.videoId] ?: 0) >= 2 || (artist[t.artistKey] ?: 0.0) < -3

    /** Sorteia sementes entre as faixas queridas (peso = gosto), não sempre as mesmas. */
    fun seeds(count: Int, exclude: Set<String> = emptySet()): List<String> {
        val pool = track.filter { (id, score) -> score > 0 && id !in exclude && id in meta }.toList().toMutableList()
        val chosen = mutableListOf<String>()
        while (pool.isNotEmpty() && chosen.size < count) {
            var pick = Random.nextDouble() * pool.sumOf { it.second }
            val i = pool.indexOfFirst { pick -= it.second; pick <= 0 }.takeIf { it >= 0 } ?: pool.lastIndex
            chosen += pool.removeAt(i).first
        }
        return chosen
    }
}

private class Weights(val artist: Double, val novelty: Double, val known: Double, val onlyNew: Boolean = false)

/** Tudo aqui pode usar a rede: chame fora da thread da interface. */
class Recommender(private val store: TasteStore, private val fetchRelated: (String) -> List<Track> = Catalog::related) {

    private fun relatedTo(seed: String): List<String> = store.related(seed, RELATED_MAX_AGE) ?: fetchRelated(seed).let { tracks ->
        store.saveTracks(tracks)
        tracks.map { it.videoId }.also { if (it.isNotEmpty()) store.saveRelated(seed, it) }
    }

    /** Pontua os candidatos de cada semente. Se nenhuma responder, repassa o erro da rede. */
    private fun candidates(seeds: List<Pair<String, Double>>): Map<String, Double> {
        val support = LinkedHashMap<String, Double>()
        var failure: Exception? = null
        for ((seed, weight) in seeds) {
            try {
                relatedTo(seed).forEachIndexed { rank, id -> support.merge(id, weight / (1 + rank / 8.0), Double::plus) }
            } catch (e: Exception) {
                failure = e
            }
        }
        if (support.isEmpty()) failure?.let { throw it }
        return support
    }

    private fun reason(track: Track, known: Double?, artist: Double, focus: Track?) = when {
        known != null && known > 0.5 -> "Uma das suas favoritas"
        artist > 1 -> "Você curte ${track.artistNames}"
        focus != null -> "Combina com “${focus.title}”"
        else -> "Novidade pra você"
    }

    private fun rank(taste: Taste, support: Map<String, Double>, w: Weights, exclude: Set<String> = emptySet(), focus: Track? = null): List<Track> {
        val top = support.values.maxOrNull() ?: return emptyList()
        return store.tracks(support.keys.toList()).mapNotNull { track ->
            if (track.videoId in exclude || taste.excluded(track)) return@mapNotNull null
            val artist = taste.artist[track.artistKey] ?: 0.0
            val known = taste.track[track.videoId]
            if (w.onlyNew && (known != null || artist > 1)) return@mapNotNull null
            val score = support.getValue(track.videoId) / top + w.artist * tanh(artist / 4) +
                (if (known == null) w.novelty else w.known * tanh(known)) -
                taste.recencyPenalty(track.videoId) + java.util.concurrent.ThreadLocalRandom.current().nextGaussian() * 0.05
            score to track.copy(reason = reason(track, known, artist, focus))
        }.sortedByDescending { it.first }.map { it.second }
    }

    fun home(): List<Mix> {
        val taste = Taste(store)
        if (taste.isEmpty) return emptyList()
        val mixes = mutableListOf<Mix>()
        val support = candidates(taste.seeds(6).map { it to 1.0 })

        val mix = diversify(rank(taste, support, Weights(0.6, 0.25, 0.3)), 25)
        if (mix.isNotEmpty()) mixes += Mix("Seu mix", "O que você curte, com algumas novidades", mix)

        val fresh = rank(taste, support, Weights(0.1, 0.6, 0.0, onlyNew = true), mix.map { it.videoId }.toSet())
        diversify(fresh, 20, perArtist = 1).takeIf { it.isNotEmpty() }
            ?.let { mixes += Mix("Descobertas", "Artistas e músicas que você ainda não ouviu", it) }

        val old = taste.track.filter { (id, score) -> score > 0.8 && taste.recencyPenalty(id) == 0.0 }
            .map { (id, score) -> id to score * minOf(3.0, 1 + (taste.hoursSince(id) ?: 0.0) / 168) }
            .sortedByDescending { it.second }.take(60).map { it.first }
        diversify(store.tracks(old), 20).takeIf { it.size >= 5 }
            ?.let { mixes += Mix("De volta às favoritas", "Faz um tempo que você não ouve estas", it) }

        store.liked().take(10).randomOrNull()?.let { focus ->
            val radio = runCatching { radio(focus, setOf(focus.videoId), 20, taste) }.getOrDefault(emptyList())
            if (radio.isNotEmpty()) mixes += Mix("Porque você curtiu “${focus.title}”", focus.artistNames, radio)
        }
        return mixes
    }

    /** Continuação a partir de uma faixa. [discovery] vai de 0 (familiar) a 1 (descobertas). */
    private fun radio(focus: Track, exclude: Set<String>, size: Int, taste: Taste, discovery: Float = DISCOVERY_DEFAULT): List<Track> {
        val seeds = listOf(focus.videoId to 3.0) + taste.seeds(2, setOf(focus.videoId)).map { it to 1.0 }
        val d = discovery.toDouble().coerceIn(0.0, 1.0)
        val weights = Weights(0.5 - 0.4 * d, 0.05 + 0.55 * d, 0.35 - 0.35 * d)
        return diversify(rank(taste, candidates(seeds), weights, exclude + focus.videoId, focus), size)
    }

    /** Próximas do DJ: parte da música atual e reage na hora ao que foi pulado ou curtido. */
    fun dj(focus: Track, exclude: Set<String>, size: Int, discovery: Float): List<Track> =
        radio(focus, exclude, size, Taste(store), discovery).map { it.copy(dj = true) }

    /** Faixa para o DJ começar sozinho: uma querida, ou algo em alta no primeiro uso. */
    fun starter(): Track? {
        Taste(store).seeds(1).firstOrNull()?.let { return store.tracks(listOf(it)).firstOrNull() }
        val artist = Catalog.topArtists().take(6).randomOrNull() ?: return null
        return Catalog.artistSongs(artist.id).also(store::saveTracks).take(5).randomOrNull()
    }

    companion object {
        /** Limita faixas por artista e evita o mesmo artista duas vezes seguidas. */
        fun diversify(tracks: List<Track>, size: Int, perArtist: Int = 2): List<Track> {
            val counts = HashMap<String, Int>()
            val picked = tracks.filter { counts.merge(it.artistKey, 1, Int::plus)!! <= perArtist }.take(max(0, size)).toMutableList()
            for (i in 1 until picked.size) {
                val previous = picked[i - 1].artistKey
                if (picked[i].artistKey != previous) continue
                val j = (i + 1 until picked.size).firstOrNull { picked[it].artistKey != previous } ?: continue
                picked[i] = picked[j].also { picked[j] = picked[i] }
            }
            return picked
        }
    }
}
