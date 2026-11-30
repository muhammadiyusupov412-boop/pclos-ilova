package uz.pclos.kamera

import android.graphics.Bitmap
import android.os.Build
import uz.pclos.kamera.core.AttrSource
import uz.pclos.kamera.core.Coco
import uz.pclos.kamera.core.CountingEngine
import uz.pclos.kamera.core.SessionLog
import uz.pclos.kamera.core.Summary
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Kamera va video fayl uchun umumiy tahlil: aniqlash -> kuzatish -> sanash -> o'lchovlar -> fayllar. */
class Analyzer(
    private val detector: Detector,
    private val attr: AttrClassifier?,
    val cfg: RunConfig,
    private val setup: SiteSetup,
    val dir: File,
    private val source: String,
    private val processFps: Int,
) {
    val log = SessionLog(dir, cfg.intervalMin)
    val engine = CountingEngine(setup.countLines().map { it.copy() }, log,
        maxAgeFrames = maxOf(10, processFps * 3), study = setup.study(cfg))
    private var frame = 0
    /** Har bir piyodaning eng yirik ko'ringan kesmasi (tekshirish uchun saqlanadi). */
    private val bestCrop = HashMap<Int, Pair<Float, Bitmap>>()
    private val cropDir = File(dir, "piyodalar")
    private val fileTs = SimpleDateFormat("HHmmss", Locale.US)

    init {
        engine.onPedestrianLogged = { id, age, gender ->
            bestCrop.remove(id)?.let { (_, b) ->
                runCatching {
                    cropDir.mkdirs()
                    File(cropDir, "${fileTs.format(Date(lastMs))}_id${id}_${age}_${gender}.jpg").outputStream().use { b.compress(Bitmap.CompressFormat.JPEG, 90, it) }
                }
                b.recycle()
            }
        }
    }

    private fun keepCrop(id: Int, bmp: Bitmap, box: uz.pclos.kamera.core.Box) {
        val prev = bestCrop[id]
        if (prev != null && prev.first >= box.h) return
        val b = box.expand(0.15f)
        val x1 = b.x1.toInt().coerceIn(0, bmp.width - 1); val y1 = b.y1.toInt().coerceIn(0, bmp.height - 1)
        val x2 = b.x2.toInt().coerceIn(x1 + 1, bmp.width); val y2 = b.y2.toInt().coerceIn(y1 + 1, bmp.height)
        val s = minOf(1f, 256f / (y2 - y1))
        val sub = Bitmap.createBitmap(bmp, x1, y1, x2 - x1, y2 - y1)
        val sc = Bitmap.createScaledBitmap(sub, maxOf(1, ((x2 - x1) * s).toInt()), maxOf(1, ((y2 - y1) * s).toInt()), true)
        if (sc !== sub && sub !== bmp) sub.recycle()
        val keep = if (sc === bmp || sc.config != Bitmap.Config.ARGB_8888) sc.copy(Bitmap.Config.ARGB_8888, false).also { if (sc !== bmp) sc.recycle() } else sc
        prev?.second?.recycle()
        bestCrop[id] = box.h to keep
    }
    var startMs = 0L; private set
    var lastMs = 0L; private set
    private val ts = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)

    private fun filterDets(d: List<uz.pclos.kamera.core.Detection>) =
        if (cfg.mode == RunConfig.MODE_VEH) d.filter { it.cls != Coco.PERSON } else d

    /** Bitta kadrni qayta ishlaydi; ekranga chiziladigan qutilarni qaytaradi. */
    fun process(bmp: Bitmap, nowMs: Long): List<OverlayView.Item> {
        if (frame == 0) startMs = nowMs
        lastMs = nowMs
        frame++
        if (bg == null) captureBackground(bmp)
        val dets = filterDets(detector.detect(bmp))
        val a = if (cfg.mode == RunConfig.MODE_VEH) null else attr
        engine.process(dets, frame, bmp.width, bmp.height, nowMs, a?.let { c -> AttrSource { id, box ->
            c.classify(bmp, box).also { if (it != null) runCatching { keepCrop(id, bmp, box) } }
        } })
        if (bestCrop.isNotEmpty()) {
            val alive = engine.tracker.tracks.mapTo(HashSet()) { it.id }
            bestCrop.keys.filter { it !in alive }.forEach { bestCrop.remove(it)?.second?.recycle() }
        }
        return engine.tracker.tracks.filter { it.lastFrame == frame && engine.tracker.confirmed(it) }
            .filter { cfg.mode != RunConfig.MODE_PED || it.isPerson }
            .map { t ->
                val label = if (t.isPerson) {
                    if (t.isRider) "#${t.id} haydovchi"
                    else engine.attrResult(t.id)?.let { "#${t.id} ${it.first} ${if (it.second == "noaniq") "" else it.second}" } ?: "#${t.id} piyoda"
                } else "#${t.id} ${Coco.vehicleName(t.cls)}"
                OverlayView.Item(t.box, label, t.isPerson)
            }
    }

    fun stats(): List<String> {
        val out = ArrayList<String>()
        val t = log.totals
        if (cfg.mode != RunConfig.MODE_VEH) {
            val ped = SessionLog.AGE_GROUPS.map { t["piyoda:$it"] ?: 0 }
            out += "Piyoda: ${ped.sum()}  (bola ${ped[0]}, kattalar ${ped[1]}, keksa ${ped[2]}, ? ${ped[3]})"
            out += "  erkak ${t["jins:erkak"] ?: 0}, ayol ${t["jins:ayol"] ?: 0}, jinsi ? ${t["jins:noaniq"] ?: 0}"
            out += if (attr == null) "Yosh/jins modeli YUKLANMADI: ${AttrClassifier.lastError ?: "fayl yo'q"}"
            else "  yosh/jins tahlili: ${engine.attrRuns} marta, juda kichik odam: ${engine.attrSmall}"
        }
        if (cfg.mode != RunConfig.MODE_PED) {
            val veh = SessionLog.VEHICLES.associateWith { t["transport:$it"] ?: 0 }
            out += "Transport: ${veh.values.sum()}"
            out += "  yengil ${veh["yengil"]}, avtobus ${veh["avtobus"]}, yuk ${veh["yuk"]}, moto ${veh["mototsikl"]}, velo ${veh["velosiped"]}"
        }
        engine.metrics?.let { m ->
            val parts = ArrayList<String>()
            if (m.waits.isNotEmpty()) parts += "kutish %.1f s".format(Locale.US, m.waits.average())
            if (m.walkSpeeds.isNotEmpty()) parts += "piyoda %.2f m/s".format(Locale.US, m.walkSpeeds.average())
            if (m.vehSpeeds.isNotEmpty()) parts += "transport %.0f km/soat".format(Locale.US, m.vehSpeeds.average())
            if (m.pets.isNotEmpty()) parts += "konflikt ${m.pets.size} (PET<1s: ${m.pets.count { it < 1.0 }})"
            if (parts.isNotEmpty()) out += parts.joinToString(", ")
        }
        return out
    }

    /** Grafik foni uchun chorraha kadri (1280 px gacha kichraytirilgan nusxa). */
    private var bg: Bitmap? = null

    private fun captureBackground(bmp: Bitmap) {
        val s = minOf(1f, 1280f / bmp.width)
        val copy = Bitmap.createScaledBitmap(bmp, (bmp.width * s).toInt(), (bmp.height * s).toInt(), true)
        bg = if (copy === bmp) bmp.copy(Bitmap.Config.ARGB_8888, false) else copy
        runCatching {
            dir.mkdirs()
            File(dir, "kadr.jpg").outputStream().use { bg!!.compress(Bitmap.CompressFormat.JPEG, 90, it) }
        }
    }

    fun writeChart() {
        val m = engine.metrics ?: return
        if (cfg.mode == RunConfig.MODE_VEH) return  // faqat transport rejimida piyodalar kuzatilmaydi
        val range = if (startMs > 0) "${ts.format(Date(startMs))} – ${ts.format(Date(lastMs))}" else ""
        runCatching {
            ConflictChart.write(dir, bg, m, setup.visibleZones(), setup.visibleLines(),
                "Piyoda–transport konflikt nuqtalari", "${cfg.site}   $range")
        }
    }

    private var lastWrite = 0L
    private var lastChart = 0L
    fun periodicSave(nowWall: Long) {
        if (nowWall - lastWrite > 30_000) { log.writeIntervals(); engine.metrics?.writeIntervals(); lastWrite = nowWall }
        if (nowWall - lastChart > 600_000) { if (lastChart > 0) writeChart(); lastChart = nowWall }
    }

    fun meta(end: Long?): List<Pair<String, String>> = buildList {
        add("chorraha" to cfg.site)
        add("manba" to source)
        add("rejim" to cfg.modeName)
        if (startMs > 0) add("boshlandi" to ts.format(Date(startMs)))
        if (end != null) add("tugadi" to ts.format(Date(end)))
        add("interval_daqiqa" to cfg.intervalMin.toString())
        add("tahlil_kadr_s" to processFps.toString())
        add("ishonch_chegara" to cfg.conf.toString())
        cfg.crosswalkLenM?.let { add("otish_joyi_uzunligi_m" to it.toString()) }
        cfg.speedDistM?.let { add("tezlik_chiziqlari_masofasi_m" to it.toString()) }
        cfg.meta.forEach { (k, v) -> if (v.isNotBlank()) add(k to v) }
        add("yosh_jins_modeli" to if (attr != null) "PaddleClas PULC person_attribute (PA-100K)" else "yo'q")
        add("aniqlash_modeli" to "YOLO11n (COCO), 416 px")
        add("qurilma" to "${Build.MANUFACTURER} ${Build.MODEL}")
    }

    fun writeInfo(end: Long?) {
        dir.mkdirs()
        val lines = meta(end).map { "${it.first}=${it.second}" } + setup.describe()
        File(dir, "malumot.txt").writeText(lines.joinToString("\n") + "\n")
    }

    /** Kuzatuv tugaganda: barcha fayllarni yozadi. */
    fun finish() {
        engine.flush()
        bestCrop.values.forEach { it.second.recycle() }; bestCrop.clear()
        val end = lastMs
        writeInfo(end)
        val dur = if (startMs > 0) (end - startMs) / 60000.0 else 0.0
        Summary.write(dir, Summary.build(meta(end), log, engine.metrics, dur))
        writeChart()
        bg?.recycle(); bg = null
    }
}
