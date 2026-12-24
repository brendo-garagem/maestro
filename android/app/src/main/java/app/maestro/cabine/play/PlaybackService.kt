package app.maestro.cabine.play

import android.app.PendingIntent
import android.content.Intent
import androidx.annotation.OptIn
import androidx.media3.common.util.UnstableApi
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import app.maestro.cabine.MainActivity
import app.maestro.cabine.session

/**
 * Mantém a música viva fora do app: enquanto toca, é um serviço em primeiro plano com os
 * controles na notificação, na tela bloqueada e no fone. O player pertence à [Session].
 */
@OptIn(UnstableApi::class)
class PlaybackService : MediaSessionService() {
    private var media: MediaSession? = null

    override fun onCreate() {
        super.onCreate()
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE)
        media = MediaSession.Builder(this, session.player).setSessionActivity(open).build()
    }

    override fun onGetSession(controller: MediaSession.ControllerInfo) = media

    /** Tirar o app dos recentes só encerra se nada estiver tocando. */
    override fun onTaskRemoved(rootIntent: Intent?) {
        if (!session.player.playWhenReady) stopSelf()
    }

    override fun onDestroy() {
        session.saveState()
        media?.release()
        media = null
        super.onDestroy()
    }
}
