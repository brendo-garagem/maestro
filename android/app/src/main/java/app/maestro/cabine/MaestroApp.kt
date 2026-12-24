package app.maestro.cabine

import android.app.Application
import android.content.Context
import app.maestro.cabine.play.Session

class MaestroApp : Application() {
    val session by lazy { Session(this) }
}

val Context.session get() = (applicationContext as MaestroApp).session
