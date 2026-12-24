package app.maestro.cabine.data

import android.content.ContentValues
import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import org.json.JSONArray
import org.json.JSONObject

data class Event(val videoId: String, val kind: String, val position: Double?, val at: Double)
data class Playlist(val id: Long, val name: String, val count: Int)

/** O que o algoritmo do DJ precisa saber do gosto e do cache. */
interface TasteStore {
    fun events(): List<Event>
    fun ratings(): Map<String, Int>
    fun liked(): List<Track>
    fun tracks(ids: List<String>): List<Track>
    fun saveTracks(tracks: List<Track>)
    fun related(seed: String, maxAgeSeconds: Long): List<String>?
    fun saveRelated(seed: String, ids: List<String>)
}

private fun now() = System.currentTimeMillis() / 1000.0

/** Mesmo esquema do Maestro para Linux: faixas, histórico, notas, listas e caches. */
class Store(context: Context) : SQLiteOpenHelper(context, "maestro.db", null, 1), TasteStore {

    override fun onConfigure(db: SQLiteDatabase) {
        db.setForeignKeyConstraintsEnabled(true)
        db.enableWriteAheadLogging()
    }

    override fun onCreate(db: SQLiteDatabase) = listOf(
        "CREATE TABLE tracks (video_id TEXT PRIMARY KEY, title TEXT NOT NULL, artists TEXT NOT NULL, album TEXT, duration INTEGER, thumb TEXT)",
        "CREATE TABLE events (id INTEGER PRIMARY KEY, video_id TEXT NOT NULL, kind TEXT NOT NULL, position REAL, at REAL NOT NULL)",
        "CREATE INDEX events_video ON events(video_id)",
        "CREATE INDEX events_at ON events(at)",
        "CREATE TABLE ratings (video_id TEXT PRIMARY KEY, value INTEGER NOT NULL, at REAL NOT NULL)",
        "CREATE TABLE playlists (id INTEGER PRIMARY KEY, name TEXT NOT NULL, created REAL NOT NULL)",
        "CREATE TABLE playlist_items (playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE, " +
            "video_id TEXT NOT NULL, pos INTEGER NOT NULL, PRIMARY KEY (playlist_id, video_id))",
        "CREATE TABLE related_cache (seed_id TEXT PRIMARY KEY, items TEXT NOT NULL, at REAL NOT NULL)",
        "CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)",
    ).forEach(db::execSQL)

    override fun onUpgrade(db: SQLiteDatabase, old: Int, new: Int) = Unit

    private fun <T> query(sql: String, vararg args: String, read: (Cursor) -> T): List<T> =
        readableDatabase.rawQuery(sql, args).use { c -> buildList { while (c.moveToNext()) add(read(c)) } }

    private fun run(sql: String, vararg args: Any?) = writableDatabase.execSQL(sql, args)

    // --- faixas ---------------------------------------------------------------

    override fun saveTracks(tracks: List<Track>) {
        val db = writableDatabase
        db.beginTransactionNonExclusive()
        try {
            for (t in tracks) {
                val artists = artistsJson(t.artists).toString()
                val added = db.insertWithOnConflict("tracks", null, ContentValues().apply {
                    put("video_id", t.videoId); put("title", t.title); put("artists", artists)
                    put("album", t.album); put("duration", t.duration); put("thumb", t.thumb)
                }, SQLiteDatabase.CONFLICT_IGNORE)
                if (added == -1L) db.execSQL(
                    "UPDATE tracks SET title = ?, artists = CASE WHEN ? = '[]' THEN artists ELSE ? END, " +
                        "album = COALESCE(?, album), duration = COALESCE(?, duration), thumb = COALESCE(?, thumb) WHERE video_id = ?",
                    arrayOf<Any?>(t.title, artists, artists, t.album, t.duration, t.thumb, t.videoId),
                )
            }
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    override fun tracks(ids: List<String>): List<Track> {
        val found = ids.distinct().chunked(500).flatMap { part ->
            query("SELECT video_id, title, artists, album, duration, thumb FROM tracks WHERE video_id IN (${part.joinToString(",") { "?" }})",
                *part.toTypedArray()) { c ->
                Track(c.getString(0), c.getString(1), artistsFrom(JSONArray(c.getString(2))), c.getString(3),
                    if (c.isNull(4)) null else c.getInt(4), c.getString(5))
            }
        }.associateBy { it.videoId }
        return ids.mapNotNull(found::get)
    }

    // --- histórico e notas ----------------------------------------------------

    fun addEvent(videoId: String, kind: String, position: Double?) =
        run("INSERT INTO events (video_id, kind, position, at) VALUES (?, ?, ?, ?)", videoId, kind, position, now())

    override fun events() = query("SELECT video_id, kind, position, at FROM events ORDER BY at") {
        Event(it.getString(0), it.getString(1), if (it.isNull(2)) null else it.getDouble(2), it.getDouble(3))
    }

    fun history(limit: Int = 100) = tracks(
        query("SELECT video_id, MAX(at) AS last FROM events GROUP BY video_id ORDER BY last DESC LIMIT $limit") { it.getString(0) })

    fun setRating(videoId: String, value: Int) =
        if (value == 0) run("DELETE FROM ratings WHERE video_id = ?", videoId)
        else run("INSERT OR REPLACE INTO ratings VALUES (?, ?, ?)", videoId, value, now())

    fun rating(videoId: String) = query("SELECT value FROM ratings WHERE video_id = ?", videoId) { it.getInt(0) }.firstOrNull() ?: 0

    override fun ratings() = query("SELECT video_id, value FROM ratings") { it.getString(0) to it.getInt(1) }.toMap()

    override fun liked() = tracks(query("SELECT video_id FROM ratings WHERE value > 0 ORDER BY at DESC") { it.getString(0) })

    // --- listas ---------------------------------------------------------------

    fun playlists() = query(
        "SELECT p.id, p.name, COUNT(i.video_id) FROM playlists p LEFT JOIN playlist_items i ON i.playlist_id = p.id " +
            "GROUP BY p.id ORDER BY p.created") { Playlist(it.getLong(0), it.getString(1), it.getInt(2)) }

    fun createPlaylist(name: String): Long =
        writableDatabase.insertOrThrow("playlists", null, ContentValues().apply { put("name", name); put("created", now()) })

    fun renamePlaylist(id: Long, name: String) = run("UPDATE playlists SET name = ? WHERE id = ?", name, id)
    fun deletePlaylist(id: Long) = run("DELETE FROM playlists WHERE id = ?", id)
    fun playlistTracks(id: Long) =
        tracks(query("SELECT video_id FROM playlist_items WHERE playlist_id = ? ORDER BY pos", "$id") { it.getString(0) })
    fun addToPlaylist(id: Long, videoId: String) = run(
        "INSERT OR IGNORE INTO playlist_items VALUES (?, ?, (SELECT COALESCE(MAX(pos), 0) + 1 FROM playlist_items WHERE playlist_id = ?))",
        id, videoId, id)
    fun removeFromPlaylist(id: Long, videoId: String) =
        run("DELETE FROM playlist_items WHERE playlist_id = ? AND video_id = ?", id, videoId)

    // --- caches e preferências ------------------------------------------------

    override fun related(seed: String, maxAgeSeconds: Long) =
        query("SELECT items, at FROM related_cache WHERE seed_id = ?", seed) { it.getString(0) to it.getDouble(1) }.firstOrNull()
            ?.takeIf { now() - it.second < maxAgeSeconds }
            ?.let { (items, _) -> JSONArray(items).let { a -> List(a.length(), a::getString) } }

    override fun saveRelated(seed: String, ids: List<String>) =
        run("INSERT OR REPLACE INTO related_cache VALUES (?, ?, ?)", seed, JSONArray(ids).toString(), now())

    fun get(key: String): String? = query("SELECT value FROM settings WHERE key = ?", key) { it.getString(0) }.firstOrNull()
    fun put(key: String, value: String) = run("INSERT OR REPLACE INTO settings VALUES (?, ?)", key, value)
}

private fun artistsJson(artists: List<Artist>) =
    JSONArray(artists.map { JSONObject().put("name", it.name).put("id", it.id ?: JSONObject.NULL) })

private fun artistsFrom(json: JSONArray) = List(json.length()) { i ->
    json.getJSONObject(i).let { Artist(it.getString("name"), if (it.isNull("id")) null else it.getString("id")) }
}
