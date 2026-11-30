package uz.pclos.kamera.core

/** Piyoda atributlari: yosh guruhi ehtimolliklari va ayol bo'lish ehtimoli. */
data class Attr(val child: Float, val adult: Float, val elderly: Float, val female: Float)

/** Kadrdan piyodaning kesmasini olib, atributlarini qaytaradigan manba (Android tomonda ONNX model). */
fun interface AttrSource {
    fun classify(trackId: Int, box: Box): Attr?
}

/**
 * Shu kamera ko'rinishida kattalarning odatdagi bo'yi (quti balandligi) oyoq nuqtasining
 * y koordinatasiga qarab qanday o'zgarishini o'rganadi (perspektiva). Odam shu joydagi
 * odatdagi bo'ydan ancha past bo'lsa - bola bo'lishi ehtimoli katta.
 */
class HeightReference(private val bins: Int = 16, private val keep: Int = 300, private val minCount: Int = 25) {
    private val data = Array(bins) { ArrayList<Float>() }
    private fun bin(y: Float) = (y * bins).toInt().coerceIn(0, bins - 1)

    fun add(footY: Float, h: Float) {
        val d = data[bin(footY)]
        d.add(h); if (d.size > keep) d.removeAt(0)
    }

    /** Shu y dagi odatdagi bo'y (median); ma'lumot yetarli bo'lmasa null. */
    fun ref(footY: Float): Float? {
        val b = bin(footY)
        var pool = data[b].toList()
        if (pool.size < minCount) pool = pool + data.getOrElse(b - 1) { arrayListOf() } + data.getOrElse(b + 1) { arrayListOf() }
        if (pool.size < minCount) return null
        val s = pool.sorted()
        return s[s.size / 2]
    }
}

/**
 * Bir kadr natijalarini qabul qilib: kuzatadi, chiziqdan o'tishni sanaydi, piyodalarning
 * yoshi/jinsini bir necha kadr bo'yicha o'rtachalab aniqlaydi va hodisalarni jurnalga yozadi.
 */
class CountingEngine(
    lines: List<CountLine>,
    private val log: SessionLog,
    private val attrSamples: Int = 8,
    private val minCropHeightPx: Float = 36f,
    private val maxAttrPerFrame: Int = 3,
    maxAgeFrames: Int = 30,
    study: StudySetup? = null,
) {
    val tracker = Tracker(maxAgeFrames = maxAgeFrames)
    private val counters = lines.map { LineCounter(it) }
    private class Sample(val a: Attr, val weight: Float)
    private val attrs = HashMap<Int, MutableList<Sample>>()
    val heights = HeightReference()
    /** Trek bo'yining shu joydagi odatdagi bo'yga nisbati (bir necha kadrdagi eng kattasi). */
    private val heightRatio = HashMap<Int, MutableList<Float>>()
    /** Piyoda hodisasi yakuniy yozilganda chaqiriladi: (trek id, yosh, jins). */
    var onPedestrianLogged: ((Int, String, String) -> Unit)? = null
    private val lastSampleFrame = HashMap<Int, Int>()
    private val pending = ArrayList<Pair<CountEvent, Int>>()  // piyoda hodisasi, trek id
    /** Diagnostika: yosh/jins modeli necha marta ishladi, necha piyoda juda kichik edi. */
    var attrRuns = 0; private set
    var attrSmall = 0; private set
    val metrics: StudyMetrics? = study?.let { StudyMetrics(it, log.dir, log::intervalStart) { id -> attrResult(id) } }

    var lines: List<CountLine> = lines
        private set

    fun attrResult(trackId: Int): Pair<String, String>? {
        val list = attrs[trackId].orEmpty()
        if (list.isEmpty() && ratioOf(trackId) == null) return null
        return decide(trackId).let { it.first to it.second }
    }

    /** Bo'y nisbati: kamida 3 ta o'lchov bo'lsa, 80-foizli qiymati (to'silib qolgan kadrlar ta'sirini kamaytiradi). */
    fun ratioOf(trackId: Int): Float? = heightRatio[trackId]?.takeIf { it.size >= 3 }?.sorted()?.let { it[(it.size * 0.8).toInt().coerceAtMost(it.size - 1)] }

    /** (yosh guruhi, jins, ishonch) */
    private fun decide(trackId: Int): Triple<String, String, Float> {
        val list = attrs[trackId].orEmpty()
        val ratio = ratioOf(trackId)
        if (list.isEmpty()) {
            // model ishlamagan (odam juda kichik), lekin bo'yi ancha past bo'lsa - bola
            return if (ratio != null && ratio < CHILD_RATIO) Triple("bola", "noaniq", 0.5f) else Triple("noaniq", "noaniq", 0f)
        }
        val ws = list.sumOf { it.weight.toDouble() }.toFloat()
        fun wavg(f: (Attr) -> Float) = list.sumOf { (f(it.a) * it.weight).toDouble() }.toFloat() / ws
        val c = wavg { it.child }; val a = wavg { it.adult }; val e = wavg { it.elderly }; val f = wavg { it.female }
        var (age, conf) = listOf("bola" to c, "kattalar" to a, "keksa" to e).maxByOrNull { it.second }!!
        val sum = c + a + e
        conf = if (sum > 0) conf / sum else 0f
        if (ratio != null) {
            if (ratio < CHILD_RATIO && age != "bola") { age = "bola"; conf = 0.6f }
            else if (ratio > ADULT_RATIO && age == "bola" && c < 0.8f) { age = if (e > a) "keksa" else "kattalar"; conf = 0.6f }
        }
        val gender = when {
            f >= 0.55f -> "ayol"
            f <= 0.45f -> "erkak"
            else -> "noaniq"
        }
        return Triple(age, gender, conf)
    }

    companion object {
        /** Shu joydagi odatdagi bo'yning 72 % idan past - bola. */
        const val CHILD_RATIO = 0.72f
        /** 85 % dan baland - bola emas. */
        const val ADULT_RATIO = 0.85f
    }

    /**
     * @param dets kadrdagi aniqlashlar (piksellarda)
     * @param w,h kadr o'lchami (aylantirilgandan keyin)
     * @param attr atribut manbai (null bo'lsa yosh aniqlanmaydi)
     */
    fun process(dets: List<Detection>, frame: Int, w: Int, h: Int, nowMs: Long, attr: AttrSource?) {
        val dead = tracker.update(dets, frame)
        var attrBudget = maxAttrPerFrame
        for (t in tracker.tracks) {
            if (t.lastFrame != frame || !tracker.confirmed(t)) continue
            // bo'y: perspektivani o'rganish va trek nisbatini yangilash (kadr chetiga tegmagan odamlar)
            if (t.isPerson && !t.isRider && t.box.y1 > 2 && t.box.y2 < h - 2 && t.box.h >= 20f) {
                val fy = t.box.y2 / h; val nh = t.box.h / h
                heights.ref(fy)?.let { r -> heightRatio.getOrPut(t.id) { ArrayList() }.apply { add(nh / r); if (size > 60) removeAt(0) } }
                if ((frame + t.id) % 5 == 0) heights.add(fy, nh)
            }
            // atribut namunasi
            if (attr != null && t.isPerson && !t.isRider && attrBudget > 0) {
                val list = attrs.getOrPut(t.id) { ArrayList() }
                val since = frame - (lastSampleFrame[t.id] ?: -100)
                if (list.size < attrSamples && since >= 2) {
                    lastSampleFrame[t.id] = frame
                    if (t.box.h < minCropHeightPx) attrSmall++
                    else {
                        attr.classify(t.id, t.box)?.let { list.add(Sample(it, minOf(t.box.h, 240f) / 120f)); attrRuns++ }
                        attrBudget--
                    }
                }
            }
            if (t.isRider) continue
            val foot = Pt(t.foot.x / w, t.foot.y / h)
            for (lc in counters) {
                if (!lc.line.accepts(t.isPerson)) continue
                val cr = lc.update(t.id, foot) ?: continue
                if (t.isPerson) {
                    val ev = CountEvent(nowMs, t.id, "piyoda", "noaniq", "noaniq", 0f, cr.line, cr.direction)
                    pending.add(ev to t.id)
                } else {
                    log.add(CountEvent(nowMs, t.id, "transport", Coco.vehicleName(t.cls), "", 1f, cr.line, cr.direction))
                }
            }
        }
        metrics?.update(tracker.tracks.filter { it.lastFrame == frame && tracker.confirmed(it) }, w, h, nowMs)
        val deadIds = dead.map { it.id }.toSet()
        finalize(deadIds, force = false, withAttr = attr != null)
        for (id in deadIds) { metrics?.forget(id); counters.forEach { it.forget(id) }; lastSampleFrame.remove(id) }
    }

    private fun finalize(deadIds: Set<Int>, force: Boolean, withAttr: Boolean) {
        val it = pending.iterator()
        while (it.hasNext()) {
            val (ev, id) = it.next()
            // trek tugaguncha kutiladi: ko'proq namuna va bo'y o'lchovi to'planadi
            val done = force || id in deadIds
            if (!done) continue
            val (age, gender, conf) = decide(id)
            log.add(ev.copy(category = age, gender = gender, confidence = conf))
            onPedestrianLogged?.invoke(id, age, gender)
            it.remove()
        }
        for (id in deadIds) { attrs.remove(id); heightRatio.remove(id) }
    }

    /** Kuzatuv to'xtatilganda: kutilayotgan barcha piyoda hodisalarini yozish. */
    fun flush() {
        metrics?.flush()
        finalize(emptySet(), force = true, withAttr = true)
        log.writeIntervals()
    }
}
