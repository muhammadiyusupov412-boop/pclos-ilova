package uz.pclos.kamera.core

/** Piyoda atributlari: yosh guruhi ehtimolliklari va ayol bo'lish ehtimoli. */
data class Attr(
    val child: Float, val adult: Float, val elderly: Float, val female: Float,
    /** Yosh ehtimollari qaysi modeldan: "pa100k" (atribut modeli) yoki "clip" (alohida yosh modeli). */
    val ageSrc: String = "pa100k",
)

/** Kadrdan piyodaning kesmasini olib, atributlarini qaytaradigan manba (Android tomonda ONNX model). */
fun interface AttrSource {
    fun classify(trackId: Int, box: Box): Attr?
}

/** Kadrdagi kesmaning rang imzosi (qayta tanish uchun; Android tomonda Bitmap dan). */
fun interface AppearanceSource {
    fun signature(box: Box): FloatArray?
}

/** Bir trekning yakuniy yosh/jins qarori. */
data class AttrVerdict(val age: String, val gender: String, val ageConf: Float, val femaleProb: Float, val ageSource: String)

/**
 * Yosh/jins qarori (Python nusxasida o'lchab tanlangan, chorraha-py attr.py):
 *  - jins: eng yirik 2 kesimning "ayol" ehtimoli o'rtachasi, chegara 0.5;
 *    eng yirik kesim 60 px dan kichik bo'lsa - "noaniq" (u yerda model ~63 % aniq, ya'ni taxmin qiladi);
 *    95 ta haqiqiy trekda: aniqlik 86 % (ilovaning eski usuli 82 %).
 *  - yosh: alohida yosh modeli (PE-Core-S, "clip") namunalari bo'lsa - faqat ularning o'rtachasi,
 *    bo'lmasa atribut modelining yosh boshi (zaif). Bo'y geometriyasi ishonchli bo'lsa:
 *    past bo'y -> bola, aniq katta bo'y -> "bola" bo'lishi mumkin emas.
 */
object AttrDecide {
    const val GENDER_TOP_K = 2
    const val MIN_TRUST_HEIGHT_PX = 60f
    const val GENDER_THRESHOLD = 0.5f

    class Sample(val a: Attr, val cropH: Float)

    fun decide(samples: List<Sample>, noChild: Boolean = false): AttrVerdict {
        if (samples.isEmpty()) return AttrVerdict("noaniq", "noaniq", 0f, Float.NaN, "")
        val clip = samples.filter { it.a.ageSrc == "clip" }
        val ageS = clip.ifEmpty { samples }
        val c = if (noChild) 0f else ageS.map { it.a.child }.average().toFloat()
        val ad = ageS.map { it.a.adult }.average().toFloat()
        val e = ageS.map { it.a.elderly }.average().toFloat()
        val best = maxOf(c, ad, e)
        val age = when (best) { c -> "bola"; e -> "keksa"; else -> "kattalar" }
        val total = c + ad + e
        val top = samples.sortedByDescending { it.cropH }.take(GENDER_TOP_K)
        val f = top.map { it.a.female }.average().toFloat()
        val gender = when {
            samples.maxOf { it.cropH } < MIN_TRUST_HEIGHT_PX -> "noaniq"
            f >= GENDER_THRESHOLD -> "ayol"
            else -> "erkak"
        }
        val src = (if (clip.isNotEmpty()) "yosh_modeli" else "atribut_modeli") + if (noChild) "+geometriya" else ""
        return AttrVerdict(age, gender, if (total > 0) best / total else 0f, f, src)
    }
}

/**
 * Bir kadr natijalarini qabul qilib: kuzatadi, chiziqdan o'tishni sanaydi, piyodalarning
 * yoshi/jinsini bir necha kadr bo'yicha o'rtachalab aniqlaydi va hodisalarni jurnalga yozadi.
 */
class CountingEngine(
    lines: List<CountLine>,
    private val log: SessionLog,
    private val attrSamples: Int = 5,
    private val minCropHeightPx: Float = 40f,
    private val maxAttrPerFrame: Int = 3,
    maxAgeFrames: Int = 30,
    study: StudySetup? = null,
    /** Yerdagi ma'lum masofa: [x1, y1, x2, y2] (0..1) va metr - tezlikni aniq hisoblash uchun. */
    private val knownDistance: FloatArray? = null,
) {
    val tracker = Tracker(maxAgeFrames = maxAgeFrames)
    private val counters = lines.map { LineCounter(it) }
    private val attrs = HashMap<Int, MutableList<AttrDecide.Sample>>()
    /** Bo'y geometriyasi (bola) va yer tekisligi uchun. */
    val stature = StaturePrior()
    private var lastFit = 0
    private var frameW = 0
    private var frameH = 0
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
        val st = stature.verdictFor(trackId)
        if (list.isEmpty() && !(st.reliable && st.age == "bola")) return null
        return verdict(trackId).let { it.age to it.gender }
    }

    /**
     * Model qarori + bo'y geometriyasi: ishonchli va past bo'y -> bola;
     * ishonchli va aniq katta bo'y (nisbat >= ADULT_RATIO, ~1.62 m dan baland) -> bola emas.
     */
    private fun verdict(trackId: Int): AttrVerdict {
        val list = attrs[trackId].orEmpty()
        val v = AttrDecide.decide(list)
        val st = stature.verdictFor(trackId)
        return when {
            st.reliable && st.age == "bola" && v.age != "bola" -> v.copy(age = "bola", ageConf = 0.9f, ageSource = "geometriya")
            st.reliable && st.ratio >= ADULT_RATIO && v.age == "bola" -> AttrDecide.decide(list, noChild = true)
            else -> v
        }
    }

    companion object {
        /** Bo'y nisbati shundan katta bo'lsa (o'rtacha kattaga nisbatan) bola deb hisoblanmaydi. */
        const val ADULT_RATIO = 0.95
    }

    /**
     * @param dets kadrdagi aniqlashlar (piksellarda)
     * @param w,h kadr o'lchami (aylantirilgandan keyin)
     * @param attr atribut manbai (null bo'lsa yosh aniqlanmaydi)
     */
    fun process(dets: List<Detection>, frame: Int, w: Int, h: Int, nowMs: Long, attr: AttrSource?, app: AppearanceSource? = null) {
        frameW = w; frameH = h
        val dead = tracker.update(dets, frame, app?.let { a -> dets.map { a.signature(it.box) } })
        var attrBudget = maxAttrPerFrame
        for (t in tracker.tracks) {
            if (t.lastFrame != frame || !tracker.confirmed(t)) continue
            // bo'y kuzatuvi (geometriya): kadr chetiga tegib turgan quti kesilgan bo'lishi mumkin
            if (t.isPerson && !t.isRider) {
                val bx = t.box
                val clipped = bx.x1 <= 1f || bx.y1 <= 1f || bx.x2 >= w - 1f || bx.y2 >= h - 1f
                stature.observe(t.id, bx.y2 / h, bx.h / h, clipped)
            }
            // atribut namunasi: 5 ta to'lgach ham kattaroq kesma uchrasa eng kichigi almashtiriladi
            // (odam kameraga yaqinlashsa namunalar yaxshilanadi; o'lchangan: 84 % -> 89 %)
            if (attr != null && t.isPerson && !t.isRider && attrBudget > 0) {
                val list = attrs.getOrPut(t.id) { ArrayList() }
                val since = frame - (lastSampleFrame[t.id] ?: -100)
                val room = list.size < attrSamples
                val better = !room && list.isNotEmpty() && t.box.h > list.minOf { it.cropH }
                if ((room || better) && since >= 3) {
                    lastSampleFrame[t.id] = frame
                    if (t.box.h < minCropHeightPx) attrSmall++
                    else {
                        attr.classify(t.id, t.box)?.let { a ->
                            attrRuns++
                            val s = AttrDecide.Sample(a, t.box.h)
                            if (room) list.add(s) else list[list.indices.minByOrNull { list[it].cropH }!!] = s
                        }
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
                    metrics?.onVehicleCounted(t.id, nowMs, t.cls)
                }
            }
        }
        // bo'y chizig'ini vaqti-vaqti bilan qayta moslash (jonli qarorlar uchun; yakuniysi flush da)
        if (frame - lastFit >= 300) { lastFit = frame; stature.fit() }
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
            val v = verdict(id)
            val st = stature.verdictFor(id)
            log.add(ev.copy(category = v.age, gender = v.gender, confidence = v.ageConf, femaleProb = v.femaleProb,
                ageSource = v.ageSource, statureRatio = if (st.reliable) st.ratio else Double.NaN))
            metrics?.onPedestrianCounted(id, ev.timeMs, v.age, v.gender)
            onPedestrianLogged?.invoke(id, v.age, v.gender)
            it.remove()
        }
        for (id in deadIds) attrs.remove(id)
    }

    /** Kuzatuv to'xtatilganda: kutilayotgan barcha piyoda hodisalarini yozish. */
    fun flush() {
        metrics?.flush()
        finalize(emptySet(), force = true, withAttr = true)
        applyStatureAndGround()
        log.writeIntervals()
    }

    /**
     * Sessiya oxirida: bo'y chizig'ini barcha piyodalar bo'yicha qayta moslab, yoshni qayta ko'rib chiqadi
     * (faqat "bola" tomonga) va yer tekisligidan bo'y (m) va yurish tezligini (m/s) hodisalarga yozadi.
     */
    private fun applyStatureAndGround() {
        val ok = stature.fit()
        val ground = if (ok && frameW > 0) metrics?.finalizeGround(stature, frameW, frameH, knownDistance) else {
            metrics?.groundNote = if (stature.suspect) stature.suspectReason else "bo'y chizig'i moslanmadi (treklar=${stature.nTracks})"
            null
        }
        log.revise { e ->
            if (e.obj != "piyoda") return@revise e
            var out = e
            if (ok) {
                val st = stature.verdictFor(e.trackId)
                if (st.reliable) {
                    out = out.copy(statureRatio = st.ratio)
                    if (st.age == "bola" && out.category != "bola") out = out.copy(category = "bola", ageSource = "geometriya")
                }
            }
            ground?.get(e.trackId)?.let { (hm, sp) -> out = out.copy(heightM = hm, speedMs = sp) }
            out
        }
    }
}
