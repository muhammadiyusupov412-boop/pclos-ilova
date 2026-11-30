package uz.pclos.kamera

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.DashPathEffect
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Typeface
import uz.pclos.kamera.core.CountLine
import uz.pclos.kamera.core.StudyMetrics
import uz.pclos.kamera.core.Zone
import java.io.File
import java.util.Locale

/**
 * Konflikt nuqtalari grafigi: chorraha kadri ustida piyoda va transport harakat yo'llari hamda
 * har bir piyoda-transport konflikti (PET < 3 s) xavf darajasi bo'yicha rangli nuqta bilan.
 * Pastda: izoh va PET taqsimoti (gistogramma).
 */
object ConflictChart {
    private val RED = Color.rgb(229, 57, 53)
    private val ORANGE = Color.rgb(251, 140, 0)
    private val YELLOW = Color.rgb(253, 216, 53)
    private val PED = Color.rgb(102, 220, 140)
    private val VEH = Color.rgb(100, 170, 255)

    private fun riskColor(pet: Double) = when { pet < 1.0 -> RED; pet < 2.0 -> ORANGE; else -> YELLOW }

    fun write(dir: File, bg: Bitmap?, m: StudyMetrics, zones: List<Zone>, lines: List<CountLine>, title: String, subtitle: String) {
        val w = 1280
        val h = if (bg != null) (w.toLong() * bg.height / bg.width).toInt() else 720
        val panel = 250
        val out = Bitmap.createBitmap(w, h + panel, Bitmap.Config.ARGB_8888)
        val c = Canvas(out)
        val p = Paint(Paint.ANTI_ALIAS_FLAG)

        // 1) fon: kadr (xiraroq)
        if (bg != null) c.drawBitmap(bg, null, RectF(0f, 0f, w.toFloat(), h.toFloat()), Paint(Paint.FILTER_BITMAP_FLAG))
        else { p.color = Color.rgb(40, 44, 52); c.drawRect(0f, 0f, w.toFloat(), h.toFloat(), p) }
        p.color = Color.argb(110, 0, 0, 0); c.drawRect(0f, 0f, w.toFloat(), h.toFloat(), p)

        // 2) zonalar va chiziqlar
        p.style = Paint.Style.STROKE; p.strokeWidth = 3f
        p.pathEffect = DashPathEffect(floatArrayOf(14f, 10f), 0f)
        for (z in zones) if (z.ready) {
            p.color = if (z.kind == Zone.Kind.CROSSWALK) Color.WHITE else Color.rgb(180, 180, 255)
            val path = Path()
            z.pts.forEachIndexed { i, pt -> if (i == 0) path.moveTo(pt.x * w, pt.y * h) else path.lineTo(pt.x * w, pt.y * h) }
            path.close(); c.drawPath(path, p)
        }
        p.pathEffect = null
        for (l in lines) {
            p.color = Color.argb(160, 255, 255, 255)
            c.drawLine(l.a.x * w, l.a.y * h, l.b.x * w, l.b.y * h, p)
        }

        // 3) harakat yo'llari
        p.strokeWidth = 2f; p.strokeJoin = Paint.Join.ROUND
        for (tr in m.paths) {
            p.color = if (tr.person) Color.argb(80, Color.red(PED), Color.green(PED), Color.blue(PED))
            else Color.argb(55, Color.red(VEH), Color.green(VEH), Color.blue(VEH))
            val path = Path()
            val a = tr.pts
            path.moveTo(a[0] * w, a[1] * h)
            var i = 2
            while (i + 1 < a.size) { path.lineTo(a[i] * w, a[i + 1] * h); i += 2 }
            c.drawPath(path, p)
        }

        // 4) konflikt nuqtalari (xavfliroqlari ustida bo'lishi uchun PET kamayish tartibida)
        for (k in m.conflicts.sortedByDescending { it.pet }) {
            val r = when { k.pet < 1.0 -> 13f; k.pet < 2.0 -> 10f; else -> 8f }
            p.style = Paint.Style.FILL; p.color = riskColor(k.pet)
            c.drawCircle(k.x * w, k.y * h, r, p)
            p.style = Paint.Style.STROKE; p.strokeWidth = 2f; p.color = Color.BLACK
            c.drawCircle(k.x * w, k.y * h, r, p)
        }

        // 5) pastki panel
        val top = h.toFloat()
        p.style = Paint.Style.FILL; p.color = Color.WHITE
        c.drawRect(0f, top, w.toFloat(), top + panel, p)
        val txt = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.rgb(33, 33, 33); textSize = 30f; typeface = Typeface.DEFAULT_BOLD }
        c.drawText(title, 24f, top + 42f, txt)
        txt.typeface = Typeface.DEFAULT; txt.textSize = 20f; txt.color = Color.rgb(90, 90, 90)
        c.drawText(subtitle, 24f, top + 72f, txt)

        val pets = m.conflicts.map { it.pet }
        val n1 = pets.count { it < 1.0 }; val n2 = pets.count { it in 1.0..1.9999 }; val n3 = pets.count { it >= 2.0 }
        txt.color = Color.rgb(33, 33, 33); txt.textSize = 22f
        var y = top + 112f
        for ((col, label) in listOf(RED to "PET < 1 s (yuqori xavf): $n1", ORANGE to "PET 1–2 s (o'rta xavf): $n2", YELLOW to "PET 2–3 s (past xavf): $n3")) {
            p.style = Paint.Style.FILL; p.color = col; c.drawCircle(38f, y - 7f, 10f, p)
            p.style = Paint.Style.STROKE; p.strokeWidth = 2f; p.color = Color.BLACK; c.drawCircle(38f, y - 7f, 10f, p)
            c.drawText(label, 60f, y, txt); y += 34f
        }
        p.style = Paint.Style.STROKE; p.strokeWidth = 4f
        p.color = PED; c.drawLine(24f, y - 7f, 52f, y - 7f, p); c.drawText("piyoda yo'li", 60f, y, txt)
        p.color = VEH; c.drawLine(240f, y - 7f, 268f, y - 7f, p); c.drawText("transport yo'li", 276f, y, txt)
        val avg = if (pets.isNotEmpty()) String.format(Locale.US, "%.2f", pets.average()) else "–"
        c.drawText("Jami: ${pets.size}   O'rtacha PET: $avg s", 470f, top + 112f, txt)

        // PET gistogrammasi (0.5 s oraliqlar)
        val gx = 820f; val gw = 430f; val gy = top + 225f; val gh = 130f
        val bins = IntArray(6); pets.forEach { bins[(it / 0.5).toInt().coerceIn(0, 5)]++ }
        val mx = maxOf(1, bins.maxOrNull() ?: 1)
        val bw = gw / 6
        txt.textSize = 18f; txt.textAlign = Paint.Align.CENTER
        for (i in 0 until 6) {
            val bh = gh * bins[i] / mx
            p.style = Paint.Style.FILL; p.color = riskColor(i * 0.5 + 0.01)
            c.drawRect(gx + i * bw + 4, gy - bh, gx + (i + 1) * bw - 4, gy, p)
            if (bins[i] > 0) c.drawText(bins[i].toString(), gx + (i + 0.5f) * bw, gy - bh - 6, txt)
            c.drawText(String.format(Locale.US, "%.1f", i * 0.5), gx + i * bw, gy + 20, txt)
        }
        c.drawText("3.0", gx + gw, gy + 20, txt)
        p.color = Color.rgb(120, 120, 120); p.strokeWidth = 2f
        c.drawLine(gx, gy, gx + gw, gy, p)
        txt.textAlign = Paint.Align.LEFT; txt.color = Color.rgb(90, 90, 90)
        c.drawText("PET taqsimoti, s", gx, top + 80f, txt)

        dir.mkdirs()
        File(dir, "konflikt_nuqtalari.png").outputStream().use { out.compress(Bitmap.CompressFormat.PNG, 100, it) }
        out.recycle()
    }
}
