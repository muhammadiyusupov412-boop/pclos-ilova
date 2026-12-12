package uz.pclos.kamera.core

import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Bitta sanash hodisasi (chiziqdan o'tish). */
data class CountEvent(
    val timeMs: Long,
    val trackId: Int,
    val obj: String,        // "piyoda" | "transport"
    val category: String,   // piyoda: bola/kattalar/keksa/noaniq; transport: yengil/avtobus/...
    val gender: String,     // piyoda: erkak/ayol/noaniq; transport: ""
    val confidence: Float,
    val line: String,
    val direction: String,
    /** Eng yirik kesimlardan olingan xom "ayol" ehtimoli (o'z chegarangizni qo'llash uchun). */
    val femaleProb: Float = Float.NaN,
    /** Yosh qayerdan: "yosh_modeli" | "atribut_modeli" | "geometriya" (+geometriya = bo'y bola emasligini tasdiqladi). */
    val ageSource: String = "",
    /** Bo'y nisbati: kuzatilgan / kutilgan kattalar bo'yi (0.86 dan past - bola). */
    val statureRatio: Double = Double.NaN,
    /** Bo'y, metr (yer tekisligidan, sessiya oxirida). */
    val heightM: Double? = null,
    /** Yurish tezligi, m/s (yer tekisligidan, sessiya oxirida). */
    val speedMs: Double? = null,
)

/**
 * Hodisalarni jurnalga yozadi va intervallar (standart 15 daqiqa) bo'yicha jamlaydi.
 * Fayllar: hodisalar.csv (har hodisa), intervallar.csv (har yangilanishda qayta yoziladi).
 */
class SessionLog(
    val dir: File,
    private val intervalMin: Int = 15,
    private val pcu: Map<String, Float> = DEFAULT_PCU,
) {
    companion object {
        val AGE_GROUPS = listOf("bola", "kattalar", "keksa", "noaniq")
        val GENDERS = listOf("erkak", "ayol")
        val VEHICLES = listOf("yengil", "avtobus", "yuk", "mototsikl", "velosiped")
        /** Yengil avtomobilga keltirish koeffitsientlari (o'z me'yoringizga moslang). */
        val DEFAULT_PCU = mapOf(
            "yengil" to 1.0f, "mototsikl" to 0.5f, "velosiped" to 0.3f,
            "avtobus" to 2.5f, "yuk" to 2.0f,
        )
        private const val BOM = "﻿"
        private const val HEADER = "vaqt,trek_id,obyekt,toifa,jins,ishonch,chiziq,yonalish,jins_ehtimol,yosh_manba,boy_nisbat,boy_m,tezlik_m_s\n"
    }

    private val tsFmt = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)
    private val eventsFile = File(dir, "hodisalar.csv")
    private val intervalsFile = File(dir, "intervallar.csv")
    // (intervalBoshi, chiziq) -> (toifa -> soni)
    private val buckets = java.util.TreeMap<Pair<Long, String>, HashMap<String, Int>>(
        compareBy<Pair<Long, String>>({ it.first }, { it.second }))
    val totals = HashMap<String, Int>()
    /** "bola:erkak" -> soni */
    val ageGender = HashMap<String, Int>()

    init {
        dir.mkdirs()
        if (!eventsFile.exists()) {
            eventsFile.writeText(BOM + HEADER)
        }
    }

    fun intervalStart(t: Long): Long {
        val ms = intervalMin * 60_000L
        // mahalliy vaqt bo'yicha yaxlitlash (15:00, 15:15, ...)
        val off = java.util.TimeZone.getDefault().getOffset(t)
        return ((t + off) / ms) * ms - off
    }

    /** Barcha hodisalar (sessiya oxirida qayta ko'rib chiqish uchun). */
    private val events = ArrayList<CountEvent>()

    private fun row(e: CountEvent): String = listOf(
        tsFmt.format(Date(e.timeMs)), e.trackId, e.obj, e.category, e.gender,
        "%.2f".format(Locale.US, e.confidence), e.line, e.direction,
        if (e.femaleProb.isNaN()) "" else "%.3f".format(Locale.US, e.femaleProb), e.ageSource,
        if (e.statureRatio.isNaN()) "" else "%.3f".format(Locale.US, e.statureRatio),
        e.heightM?.let { "%.2f".format(Locale.US, it) } ?: "", e.speedMs?.let { "%.2f".format(Locale.US, it) } ?: "",
    ).joinToString(",") + "\n"

    @Synchronized
    fun add(e: CountEvent) {
        events.add(e)
        eventsFile.appendText(row(e))
        tally(e)
    }

    private fun tally(e: CountEvent) {
        val key = intervalStart(e.timeMs) to e.line
        val m = buckets.getOrPut(key) { HashMap() }
        val k = "${e.obj}:${e.category}"
        m[k] = (m[k] ?: 0) + 1
        if (e.obj == "piyoda" && e.gender.isNotEmpty()) {
            m["jins:${e.gender}"] = (m["jins:${e.gender}"] ?: 0) + 1
            val ag = "yj:${e.category}:${e.gender}"  // yosh guruhi x jins
            m[ag] = (m[ag] ?: 0) + 1
            ageGender["${e.category}:${e.gender}"] = (ageGender["${e.category}:${e.gender}"] ?: 0) + 1
        }
        totals[k] = (totals[k] ?: 0) + 1
        if (e.obj == "piyoda" && e.gender.isNotEmpty()) totals["jins:${e.gender}"] = (totals["jins:${e.gender}"] ?: 0) + 1
    }

    /** Hodisalarni qayta ko'rib chiqadi (masalan sessiya oxirida bo'y bo'yicha yosh), jamlanmalar va hodisalar.csv qayta yoziladi. */
    @Synchronized
    fun revise(f: (CountEvent) -> CountEvent) {
        for (i in events.indices) events[i] = f(events[i])
        buckets.clear(); totals.clear(); ageGender.clear()
        events.forEach { tally(it) }
        val sb = StringBuilder(BOM).append(HEADER)
        events.forEach { sb.append(row(it)) }
        eventsFile.writeText(sb.toString())
    }

    @Synchronized
    fun eventsSnapshot(): List<CountEvent> = events.toList()

    /** Barcha chiziqlar bo'yicha bitta intervaldagi eng katta son (masalan HCM n15). */
    @Synchronized
    fun peakInterval(obj: String): Int {
        val byT = HashMap<Long, Int>()
        for ((key, m) in buckets) byT[key.first] = (byT[key.first] ?: 0) + m.filterKeys { it.startsWith("$obj:") }.values.sum()
        return byT.values.maxOrNull() ?: 0
    }

    @Synchronized
    fun pcuTotal(): Double = VEHICLES.sumOf { ((totals["transport:$it"] ?: 0) * (pcu[it] ?: 1f)).toDouble() }

    val intervalMinutes get() = intervalMin

    @Synchronized
    fun writeIntervals() {
        val sb = StringBuilder(BOM)
        val head = mutableListOf("interval_boshi", "interval_oxiri", "chiziq")
        AGE_GROUPS.forEach { head += "piyoda_$it" }
        head += listOf("piyoda_jami", "erkak", "ayol", "jinsi_noaniq")
        for (a in AGE_GROUPS.take(3)) for (g in GENDERS) head += "${a}_$g"
        AGE_GROUPS.take(3).forEach { head += "${it}_%" }
        VEHICLES.forEach { head += it }
        head += listOf("transport_jami", "keltirilgan_birlik", "soatlik_jadallik_avt", "soatlik_jadallik_kb")
        VEHICLES.forEach { head += "${it}_%" }
        sb.append(head.joinToString(",")).append('\n')
        val hours = intervalMin / 60.0
        for ((key, m) in buckets) {
            val (start, line) = key
            val row = mutableListOf<Any>(tsFmt.format(Date(start)), tsFmt.format(Date(start + intervalMin * 60_000L)), line)
            val ped = AGE_GROUPS.map { m["piyoda:$it"] ?: 0 }
            val pedTotal = ped.sum()
            row.addAll(ped); row += pedTotal
            row += (m["jins:erkak"] ?: 0); row += (m["jins:ayol"] ?: 0); row += (m["jins:noaniq"] ?: 0)
            for (a in AGE_GROUPS.take(3)) for (g in GENDERS) row += (m["yj:$a:$g"] ?: 0)
            ped.take(3).forEach { row += pct(it, pedTotal) }
            val veh = VEHICLES.map { m["transport:$it"] ?: 0 }
            val vehTotal = veh.sum()
            val pcuSum = VEHICLES.indices.sumOf { (veh[it] * (pcu[VEHICLES[it]] ?: 1f)).toDouble() }
            row.addAll(veh); row += vehTotal
            row += "%.1f".format(Locale.US, pcuSum)
            row += "%.0f".format(Locale.US, vehTotal / hours)
            row += "%.0f".format(Locale.US, pcuSum / hours)
            veh.forEach { row += pct(it, vehTotal) }
            sb.append(row.joinToString(",")).append('\n')
        }
        intervalsFile.writeText(sb.toString())
    }

    private fun pct(x: Int, total: Int) = if (total == 0) "0.0" else "%.1f".format(Locale.US, 100.0 * x / total)
}
