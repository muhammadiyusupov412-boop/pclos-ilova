package uz.pclos.kamera

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.media.MediaMuxer
import uz.pclos.kamera.core.CountLine
import java.io.File

/**
 * Belgilangan video: har bir kadr ramkalar, trek raqami, yosh/jins yorlig'i, sanash chiziqlari va
 * jami hisob bilan H.264 MP4 ga yoziladi (MediaCodec, YUV kirish; vaqt belgisi kadr vaqtidan olinadi,
 * shuning uchun video asl tezlikda o'ynaydi).
 */
class AnnotatedVideo(private val out: File, srcW: Int, srcH: Int, private val fps: Int) : AutoCloseable {
    private val w: Int
    private val h: Int
    private val codec: MediaCodec
    private val muxer: MediaMuxer
    private var track = -1
    private var muxing = false
    private val info = MediaCodec.BufferInfo()
    private val canvasBmp: Bitmap
    private val canvas: Canvas
    private val argb: IntArray
    private var closed = false
    private var lastPts = 0L

    private val boxPed = Paint().apply { color = Color.rgb(60, 220, 90); style = Paint.Style.STROKE; strokeWidth = 3f }
    private val boxVeh = Paint().apply { color = Color.rgb(255, 160, 40); style = Paint.Style.STROKE; strokeWidth = 3f }
    private val linePaint = Paint().apply { strokeWidth = 4f; isAntiAlias = true }
    private val label = Paint().apply { color = Color.WHITE; textSize = 20f; isAntiAlias = true; isFakeBoldText = true }
    private val labelBg = Paint().apply { style = Paint.Style.FILL }
    private val head = Paint().apply { color = Color.WHITE; textSize = 22f; isAntiAlias = true }
    private val panel = Paint().apply { color = Color.argb(160, 0, 0, 0) }
    private val lineColors = intArrayOf(Color.rgb(255, 230, 0), Color.rgb(0, 200, 255), Color.rgb(255, 80, 200), Color.rgb(160, 255, 160))

    init {
        val s = minOf(1f, 1280f / srcW)
        w = ((srcW * s).toInt() / 2) * 2
        h = ((srcH * s).toInt() / 2) * 2
        val fmt = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, w, h).apply {
            setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible)
            setInteger(MediaFormat.KEY_BIT_RATE, 4_000_000)
            setInteger(MediaFormat.KEY_FRAME_RATE, maxOf(1, fps))
            setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 2)
        }
        codec = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
        codec.configure(fmt, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
        codec.start()
        out.parentFile?.mkdirs()
        muxer = MediaMuxer(out.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
        canvasBmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        canvas = Canvas(canvasBmp)
        argb = IntArray(w * h)
    }

    /** Bitta kadrni chizib, kodlaydi. [ptsUs] - videodagi vaqt (mikrosoniya). */
    fun write(frame: Bitmap, items: List<OverlayView.Item>, lines: List<CountLine>, header: List<String>, ptsUs: Long) {
        if (closed) return
        lastPts = maxOf(lastPts + 1, ptsUs)
        val sx = w.toFloat() / frame.width; val sy = h.toFloat() / frame.height
        canvas.drawBitmap(frame, null, RectF(0f, 0f, w.toFloat(), h.toFloat()), Paint(Paint.FILTER_BITMAP_FLAG))
        lines.forEachIndexed { i, l ->
            linePaint.color = lineColors[i % lineColors.size]
            canvas.drawLine(l.a.x * w, l.a.y * h, l.b.x * w, l.b.y * h, linePaint)
        }
        for (it in items) {
            val r = RectF(it.box.x1 * sx, it.box.y1 * sy, it.box.x2 * sx, it.box.y2 * sy)
            val p = if (it.person) boxPed else boxVeh
            canvas.drawRect(r, p)
            val tw = label.measureText(it.label) + 8
            labelBg.color = p.color
            val top = maxOf(0f, r.top - 24)
            canvas.drawRect(r.left, top, r.left + tw, top + 24, labelBg)
            canvas.drawText(it.label, r.left + 4, top + 19, label)
        }
        if (header.isNotEmpty()) {
            val hh = 10 + 28f * header.size
            canvas.drawRect(0f, 0f, minOf(w.toFloat(), 20 + header.maxOf { head.measureText(it) }), hh, panel)
            header.forEachIndexed { i, s -> canvas.drawText(s, 10f, 30f + 28f * i, head) }
        }
        canvasBmp.getPixels(argb, 0, w, 0, 0, w, h)
        val idx = codec.dequeueInputBuffer(20_000)
        if (idx >= 0) {
            val img = codec.getInputImage(idx)
            if (img != null) {
                fillYuv(img)
                codec.queueInputBuffer(idx, 0, w * h * 3 / 2, lastPts, 0)
            } else codec.queueInputBuffer(idx, 0, 0, lastPts, 0)
        }
        drain(false)
    }

    private fun fillYuv(img: android.media.Image) {
        val y = img.planes[0]; val u = img.planes[1]; val v = img.planes[2]
        val yb = y.buffer; val ub = u.buffer; val vb = v.buffer
        for (row in 0 until h) {
            var pos = row * y.rowStride
            val base = row * w
            for (col in 0 until w) {
                val c = argb[base + col]
                val r = (c shr 16) and 0xFF; val g = (c shr 8) and 0xFF; val b = c and 0xFF
                yb.put(pos, (((66 * r + 129 * g + 25 * b + 128) shr 8) + 16).toByte())
                pos += y.pixelStride
            }
        }
        for (row in 0 until h / 2) {
            for (col in 0 until w / 2) {
                val c = argb[(row * 2) * w + col * 2]
                val r = (c shr 16) and 0xFF; val g = (c shr 8) and 0xFF; val b = c and 0xFF
                ub.put(row * u.rowStride + col * u.pixelStride, (((-38 * r - 74 * g + 112 * b + 128) shr 8) + 128).toByte())
                vb.put(row * v.rowStride + col * v.pixelStride, (((112 * r - 94 * g - 18 * b + 128) shr 8) + 128).toByte())
            }
        }
    }

    private fun drain(end: Boolean) {
        var waits = 0
        while (true) {
            val idx = codec.dequeueOutputBuffer(info, if (end) 10_000 else 0)
            when {
                idx == MediaCodec.INFO_TRY_AGAIN_LATER -> if (!end || ++waits > 200) return
                idx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED -> { track = muxer.addTrack(codec.outputFormat); muxer.start(); muxing = true }
                idx >= 0 -> {
                    val buf = codec.getOutputBuffer(idx)
                    if (buf != null && info.size > 0 && muxing && (info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0) {
                        buf.position(info.offset); buf.limit(info.offset + info.size)
                        muxer.writeSampleData(track, buf, info)
                    }
                    codec.releaseOutputBuffer(idx, false)
                    if ((info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) return
                }
            }
        }
    }

    override fun close() {
        if (closed) return
        closed = true
        runCatching {
            val idx = codec.dequeueInputBuffer(50_000)
            if (idx >= 0) codec.queueInputBuffer(idx, 0, 0, lastPts + 1, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
            drain(true)
        }
        runCatching { codec.stop() }; runCatching { codec.release() }
        runCatching { if (muxing) muxer.stop() }; runCatching { muxer.release() }
        canvasBmp.recycle()
    }
}
