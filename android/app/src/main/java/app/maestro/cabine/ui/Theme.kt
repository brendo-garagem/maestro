@file:OptIn(ExperimentalTextApi::class)

package app.maestro.cabine.ui

import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.sp
import app.maestro.cabine.R

/** Paleta Cabine: preto de cabine, papel e um único acento (Sinal). */
object Cabine {
    val Fundo = Color(0xFF0F0F10)
    val Painel = Color(0xFF17171A)
    val Painel2 = Color(0xFF202024)
    val Trilho = Color(0xFF45454B)
    val Papel = Color(0xFFF2F0EB)
    val Mudo = Color(0xFFA3A19B)
    val Sinal = Color(0xFFFF6A1A)
    val Tinta = Color(0xFF0F0F10)
    val Perigo = Color(0xFFE5484D)
    val Movimento = CubicBezierEasing(.2f, .8f, .2f, 1f)
    const val TEMPO = 180
}

private val Display = FontFamily(
    Font(R.font.big_shoulders, FontWeight.ExtraBold, variationSettings = FontVariation.Settings(FontVariation.weight(800))))

@Composable
fun CabineTheme(content: @Composable () -> Unit) = MaterialTheme(
    colorScheme = darkColorScheme(
        primary = Cabine.Sinal, onPrimary = Cabine.Tinta, background = Cabine.Fundo, onBackground = Cabine.Papel,
        surface = Cabine.Painel, onSurface = Cabine.Papel, onSurfaceVariant = Cabine.Mudo, outline = Cabine.Trilho,
        surfaceContainer = Cabine.Painel2, surfaceContainerHigh = Cabine.Painel2, surfaceContainerLow = Cabine.Painel,
        error = Cabine.Perigo),
    content = content)

/** Título em caixa alta na letra da marca. */
@Composable
fun Title(text: String, modifier: Modifier = Modifier, size: TextUnit = 28.sp, maxLines: Int = 1) = Text(
    text.uppercase(), modifier, color = Cabine.Papel, maxLines = maxLines, overflow = TextOverflow.Ellipsis,
    style = TextStyle(fontFamily = Display, fontWeight = FontWeight.ExtraBold, fontSize = size, lineHeight = size * 1.05f))

/** Etiqueta pequena e espaçada, como a serigrafia de uma mesa. */
@Composable
fun Kicker(text: String, modifier: Modifier = Modifier, color: Color = Cabine.Mudo) = Text(
    text.uppercase(), modifier, color = color, fontSize = 11.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.4.sp,
    maxLines = 1, overflow = TextOverflow.Ellipsis)

@Composable
fun Body(text: String, modifier: Modifier = Modifier, color: Color = Cabine.Papel, size: TextUnit = 15.sp,
         weight: FontWeight = FontWeight.Normal, maxLines: Int = 1) =
    Text(text, modifier, color = color, fontSize = size, fontWeight = weight, maxLines = maxLines, overflow = TextOverflow.Ellipsis)
