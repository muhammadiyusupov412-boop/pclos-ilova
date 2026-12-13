package uz.pclos.kamera

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import uz.pclos.kamera.core.Attr
import uz.pclos.kamera.core.Box
import java.nio.FloatBuffer
import kotlin.math.exp

/**
 * Piyoda atributlari modeli: PaddleClas PULC "person_attribute" (PA-100K ma'lumotlar to'plamida
 * o'qitilgan, 26 atribut). PULC tartibi (PaddleClas attr_rec.py PersonAttribute):
 * 19 AgeLess18, 20 Age18-60, 21 AgeOver60, 22 Female. (Asl PA-100K tartibidan farq qiladi!)
 * Kirish: 1x3x256x192 RGB, ImageNet normallashtirish.
 */
class AttrClassifier private constructor(
    private val session: OrtSession,
    baseName: String,
    private val tta: Boolean,
    /** Alohida yosh modeli (bo'lsa yosh shundan olinadi). */
    private val age: AgeClassifier?,
    /** Kamera rejimida yosh modeli kamida shuncha ms oralatib ishlaydi (kadr tezligi tushmasin). */
    private val ageMinIntervalMs: Long,
) : AutoCloseable {
    val name: String = if (age != null) "$baseName + ${AgeClassifier.NAME}" else "$baseName (yosh modeli yuklanmadi: ${AgeClassifier.lastError ?: "fayl yo'q"})"
    private var lastAgeMs = 0L
    companion object {
        const val ASSET = "pa100k_attr.onnx"            // PP-Human PP-LCNet_x1_0 (tez)
        const val ASSET_ACCURATE = "attr_hgnet_tiny.onnx"  // PP-Human PP-HGNet_tiny (aniq, sekinroq)
        private const val H = 256
        private const val W = 192
        private val MEAN = floatArrayOf(0.485f, 0.456f, 0.406f)
        private val STD = floatArrayOf(0.229f, 0.224f, 0.225f)

        /** Oxirgi yuklash xatosi (ekranda ko'rsatish uchun). */
        @Volatile var lastError: String? = null

        /** Model ilovaga qo'shilmagan yoki yuklanmasa null qaytaradi. */
        fun createOrNull(ctx: Context, accurate: Boolean = false): AttrClassifier? {
            val age = AgeClassifier.createOrNull(ctx)
            val interval = if (accurate) 0L else 1500L  // kamera: kadr tezligi tushmasin
            return (if (accurate) load(ctx, ASSET_ACCURATE, "PP-Human PP-HGNet_tiny atribut modeli (mA 95.2)", false, age, interval) else null)
                ?: load(ctx, ASSET, "PP-Human PP-LCNet_x1_0 atribut modeli (mA 94.5) + flip TTA", true, age, interval)
        }

        private fun load(ctx: Context, asset: String, name: String, tta: Boolean, age: AgeClassifier?, interval: Long): AttrClassifier? = try {
            val bytes = ctx.assets.open(asset).use { it.readBytes() }
            val opts = OrtSession.SessionOptions().apply {
                setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
                setIntraOpNumThreads(if (tta) 2 else 4)
            }
            AttrClassifier(OrtEnvironment.getEnvironment().createSession(bytes, opts), name, tta, age, interval).also { lastError = null }
        } catch (t: Throwable) {
            lastError = "${t.javaClass.simpleName}: ${t.message}"
            null
        }
    }

    private val env = OrtEnvironment.getEnvironment()
    private val inputName = session.inputNames.first()
    // 2 ta rasm: asl va oynadek aylantirilgan (flip TTA - natijalar o'rtachalanadi)
    private val input = FloatBuffer.allocate(2 * 3 * H * W)
    private val pixels = IntArray(H * W)

    fun classify(frame: Bitmap, box: Box): Attr? {
        // biroz kengaytirilgan kesma
        val b = box.expand(0.1f)
        val x1 = b.x1.toInt().coerceIn(0, frame.width - 1)
        val y1 = b.y1.toInt().coerceIn(0, frame.height - 1)
        val x2 = b.x2.toInt().coerceIn(x1 + 1, frame.width)
        val y2 = b.y2.toInt().coerceIn(y1 + 1, frame.height)
        if (x2 - x1 < 8 || y2 - y1 < 16) return null
        val crop = Bitmap.createBitmap(frame, x1, y1, x2 - x1, y2 - y1)
        val scaled = Bitmap.createScaledBitmap(crop, W, H, true)
        scaled.getPixels(pixels, 0, W, 0, 0, W, H)
        if (scaled !== crop) scaled.recycle()
        if (crop !== frame) crop.recycle()
        val plane = H * W
        val arr = input.array()
        val off = 3 * plane  // ikkinchi (aylantirilgan) rasm
        for (y in 0 until H) for (x in 0 until W) {
            val i = y * W + x
            val j = y * W + (W - 1 - x)
            val c = pixels[i]
            val r = (((c shr 16) and 0xFF) / 255f - MEAN[0]) / STD[0]
            val g = (((c shr 8) and 0xFF) / 255f - MEAN[1]) / STD[1]
            val b = ((c and 0xFF) / 255f - MEAN[2]) / STD[2]
            arr[i] = r; arr[i + plane] = g; arr[i + 2 * plane] = b
            arr[off + j] = r; arr[off + j + plane] = g; arr[off + j + 2 * plane] = b
        }
        input.clear()
        val n = if (tta) 2L else 1L
        if (!tta) input.limit(3 * plane)
        val outs = OnnxTensor.createTensor(env, input, longArrayOf(n, 3, H.toLong(), W.toLong())).use { t ->
            session.run(mapOf(inputName to t)).use { res ->
                @Suppress("UNCHECKED_CAST")
                (res[0].value as Array<FloatArray>).map { it.copyOf() }
            }
        }
        val needSigmoid = outs.any { o -> o.any { it < 0f || it > 1f } }
        fun p(i: Int) = outs.map { o -> if (needSigmoid) 1f / (1f + exp(-o[i])) else o[i] }.average().toFloat()
        val now = System.currentTimeMillis()
        val ap = if (age != null && now - lastAgeMs >= ageMinIntervalMs) {
            lastAgeMs = now
            age.classify(frame, box)
        } else null
        return if (ap != null) Attr(child = ap[0], adult = ap[1], elderly = ap[2], female = p(22), ageSrc = "clip")
        else Attr(child = p(19), adult = p(20), elderly = p(21), female = p(22))
    }

    override fun close() { session.close(); age?.close() }
}
