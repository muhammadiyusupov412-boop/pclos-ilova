package uz.pclos.kamera

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import uz.pclos.kamera.core.Box
import java.nio.FloatBuffer
import kotlin.math.exp

/**
 * Alohida yosh modeli: Meta PE-Core-S-16-384 (CLIP turidagi model) tasvir kodlovchisi,
 * "bola / katta / keksa" matn tavsiflari bilan zero-shot. Model ichida matn vektorlari tayyor,
 * chiqishi - 3 ta logit (bola, kattalar, keksa). Vaznlar int8 (per-channel), ~33 MB.
 *
 * Sinov rasmlarida (19 bola, 48 katta, 11 keksa kesmasi) o'lchangan:
 *   bola-boshqalar AUC 0.85 (eski atribut modeli 0.54-0.78), keksa-boshqalar AUC 0.74.
 * BIAS: chorrahada kattalar ko'pchilik (~80 %), shuning uchun bolaga siljish kichik (+0.25):
 *   sinovda bola 58 %, katta 71 %, keksa 73 % to'g'ri (+0.75 da bola 79 %, lekin katta 62 %).
 * Eksport: aqlli_kamera/tools/yosh_modeli_eksport.py
 */
class AgeClassifier private constructor(private val session: OrtSession) : AutoCloseable {
    companion object {
        const val ASSET = "age_pecore_s_int8.onnx"
        const val NAME = "PE-Core-S yosh modeli (zero-shot)"
        private const val S = 384
        private val BIAS = floatArrayOf(0.25f, 0f, -0.75f)

        @Volatile var lastError: String? = null

        fun createOrNull(ctx: Context): AgeClassifier? = try {
            val bytes = ctx.assets.open(ASSET).use { it.readBytes() }
            val opts = OrtSession.SessionOptions().apply {
                setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
                setIntraOpNumThreads(4)
            }
            AgeClassifier(OrtEnvironment.getEnvironment().createSession(bytes, opts)).also { lastError = null }
        } catch (t: Throwable) {
            lastError = "${t.javaClass.simpleName}: ${t.message}"
            null
        }
    }

    private val env = OrtEnvironment.getEnvironment()
    private val inputName = session.inputNames.first()
    private val input = FloatBuffer.allocate(3 * S * S)
    private val pixels = IntArray(S * S)

    /** Ehtimollar [bola, kattalar, keksa] yoki null (kesma juda kichik). */
    fun classify(frame: Bitmap, box: Box): FloatArray? {
        val b = box.expand(0.05f)
        val x1 = b.x1.toInt().coerceIn(0, frame.width - 1)
        val y1 = b.y1.toInt().coerceIn(0, frame.height - 1)
        val x2 = b.x2.toInt().coerceIn(x1 + 1, frame.width)
        val y2 = b.y2.toInt().coerceIn(y1 + 1, frame.height)
        if (x2 - x1 < 8 || y2 - y1 < 16) return null
        val crop = Bitmap.createBitmap(frame, x1, y1, x2 - x1, y2 - y1)
        // sinovdagi kabi: kvadratga cho'zib o'lchamini o'zgartirish
        val scaled = Bitmap.createScaledBitmap(crop, S, S, true)
        scaled.getPixels(pixels, 0, S, 0, 0, S, S)
        if (scaled !== crop) scaled.recycle()
        if (crop !== frame) crop.recycle()
        val plane = S * S
        val arr = input.array()
        for (i in 0 until plane) {
            val c = pixels[i]
            arr[i] = ((c shr 16) and 0xFF) / 127.5f - 1f
            arr[i + plane] = ((c shr 8) and 0xFF) / 127.5f - 1f
            arr[i + 2 * plane] = (c and 0xFF) / 127.5f - 1f
        }
        input.clear()
        val logits = OnnxTensor.createTensor(env, input, longArrayOf(1, 3, S.toLong(), S.toLong())).use { t ->
            session.run(mapOf(inputName to t)).use { res ->
                @Suppress("UNCHECKED_CAST")
                (res[0].value as Array<FloatArray>)[0].copyOf()
            }
        }
        for (k in 0..2) logits[k] += BIAS[k]
        val m = logits.max()
        val e = FloatArray(3) { exp(logits[it] - m) }
        val sum = e.sum()
        return FloatArray(3) { e[it] / sum }
    }

    override fun close() { session.close() }
}
