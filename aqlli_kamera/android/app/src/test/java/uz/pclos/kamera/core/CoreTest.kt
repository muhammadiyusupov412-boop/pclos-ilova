package uz.pclos.kamera.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

class CoreTest {
    @Test
    fun lineCountsOncePerTrack() {
        val lc = LineCounter(CountLine("L", Pt(0f, 0.5f), Pt(1f, 0.5f), CountLine.Target.ALL))
        assertNull(lc.update(1, Pt(0.5f, 0.4f)))
        val c = lc.update(1, Pt(0.5f, 0.6f))
        assertNotNull(c)
        assertNull(lc.update(1, Pt(0.5f, 0.4f)))  // qaytib o'tsa ham qayta sanalmaydi
        assertEquals("L", c!!.line)
    }

    @Test
    fun directionsDiffer() {
        val line = CountLine("L", Pt(0f, 0.5f), Pt(1f, 0.5f), CountLine.Target.ALL)
        val lc = LineCounter(line)
        lc.update(1, Pt(0.5f, 0.4f)); val down = lc.update(1, Pt(0.5f, 0.6f))!!
        lc.update(2, Pt(0.5f, 0.6f)); val up = lc.update(2, Pt(0.5f, 0.4f))!!
        assertTrue(down.direction != up.direction)
    }

    @Test
    fun trackerKeepsIdentity() {
        val tr = Tracker()
        for (f in 0 until 10) {
            tr.update(listOf(
                Detection(Box(10f + f * 5, 100f, 40f + f * 5, 180f), Coco.PERSON, 0.9f),
                Detection(Box(300f - f * 10, 50f, 400f - f * 10, 120f), Coco.CAR, 0.9f),
            ), f)
        }
        assertEquals(2, tr.tracks.size)
        assertTrue(tr.tracks.all { it.hits == 10 })
    }

    @Test
    fun riderIsNotPedestrian() {
        val tr = Tracker()
        for (f in 0 until 6) {
            tr.update(listOf(
                Detection(Box(100f, 50f, 140f, 150f), Coco.PERSON, 0.9f),
                Detection(Box(95f, 110f, 145f, 160f), Coco.BICYCLE, 0.9f),
            ), f)
        }
        val person = tr.tracks.first { it.isPerson }
        assertTrue(person.isRider)
    }

    private fun tmp(): File = Files.createTempDirectory("pclos").toFile()

    @Test
    fun engineCountsAndAggregates() {
        val dir = tmp()
        val log = SessionLog(dir, 15)
        val lines = listOf(
            CountLine("piyoda", Pt(0f, 0.5f), Pt(1f, 0.5f), CountLine.Target.PEDESTRIAN),
            CountLine("transport", Pt(0.5f, 0f), Pt(0.5f, 1f), CountLine.Target.VEHICLE),
        )
        val eng = CountingEngine(lines, log, attrSamples = 3)
        val attr = AttrSource { _, _ -> Attr(child = 0.8f, adult = 0.3f, elderly = 0.05f, female = 0.9f) }
        val t0 = 1_700_000_000_000L
        // piyoda yuqoridan pastga yuradi (y: 100 -> 300), mashina chapdan o'ngga (x: 100 -> 500)
        for (f in 0 until 20) {
            val dets = listOf(
                Detection(Box(200f, 20f + f * 15, 240f, 120f + f * 15), Coco.PERSON, 0.9f),
                Detection(Box(50f + f * 25, 300f, 150f + f * 25, 360f), Coco.BUS, 0.9f),
            )
            eng.process(dets, f, 640, 480, t0 + f * 100L, attr)
        }
        eng.flush()
        assertEquals(1, log.totals["piyoda:bola"])
        assertEquals(1, log.totals["transport:avtobus"])
        val csv = File(dir, "intervallar.csv").readLines()
        assertEquals(3, csv.size) // sarlavha + 2 chiziq
        val ev = File(dir, "hodisalar.csv").readLines()
        assertTrue(ev.any { it.contains(",piyoda,bola,ayol,") })
        val head = csv[0].split(","); val row = csv.drop(1).map { it.split(",") }.first { it[2] == "piyoda" }
        assertEquals("1", row[head.indexOf("bola_ayol")])
        assertEquals("1", row[head.indexOf("ayol")])
    }

    @Test
    fun intervalsAlignToQuarterHour() {
        val log = SessionLog(tmp(), 15)
        val t = 1_700_000_000_000L
        val s = log.intervalStart(t)
        assertTrue(s <= t && t - s < 15 * 60_000L)
        val off = java.util.TimeZone.getDefault().getOffset(s)
        assertEquals(0L, (s + off) % (15 * 60_000L))
    }
}

class HeightTest {
    /** Perspektivali sahna: 1.70 m odamning normallangan balandligi h = K*(y - Y0). */
    private val K = 0.9; private val Y0 = 0.1

    @Test
    fun statureFindsChild() {
        val sp = StaturePrior()
        val heights = (0 until 20).map { 1.70 + 0.07 * kotlin.math.sin(it * 1.7) } + listOf(1.20)
        for ((id, H) in heights.withIndex()) {
            for (k in 0 until 30) {
                val y = 0.4 + 0.5 * k / 29.0
                sp.observe(id, y.toFloat(), (K * (y - Y0) * H / 1.70).toFloat(), false)
            }
        }
        assertTrue("fit ${sp.fitQuality} ${sp.suspectReason}", sp.fit())
        assertEquals("trek-ichi", sp.fitMethod)
        assertEquals("bola", sp.verdictFor(20).age)
        for (id in 0 until 20) assertEquals("id $id", "kattalar", sp.verdictFor(id).age)
        assertTrue("ratio ${sp.verdictFor(20).ratio}", sp.verdictFor(20).ratio in 0.66..0.75)
    }

    @Test
    fun groundPlaneMetric() {
        val W = 1280; val Hh = 960; val f = 1000.0; val hc = 6.0; val v0 = 100.0
        val a = 1.70 / hc; val b = -a * v0 / Hh
        fun px(X: Double, R: Double) = doubleArrayOf(W / 2.0 + X * f / R, v0 + f * hc / R)
        val gp = GroundPlane.fromLine(a, b, W, Hh, fPx = f)!!
        assertEquals(6.0, gp.camHeightM, 1e-6)
        val p1 = px(-2.0, 15.0); val p2 = px(3.0, 25.0)
        val (d, _) = gp.distanceM(p1[0], p1[1], p2[0], p2[1])!!
        assertEquals(kotlin.math.hypot(5.0, 10.0), d, 1e-6)
        val fk = GroundPlane.focalFromKnownDistance(a, b, W, Hh, p1[0], p1[1], p2[0], p2[1], kotlin.math.hypot(5.0, 10.0))!!
        assertEquals(f, fk, 1.0)
        // 1.20 m odamning bo'yi
        val p = px(0.0, 12.0)
        assertEquals(1.20, gp.heightM(p[1] / Hh, 1.20 * f / 12.0)!!, 1e-6)
        // piyodalar to'plamidan fokus: har xil yo'nalishda 1.3 m/s yurganlar
        val tracks = (0 until 16).map { k ->
            val ang = Math.PI * k / 16
            val vx = 1.3 * kotlin.math.cos(ang); val vr = 1.3 * kotlin.math.sin(ang)
            (0 until 60).map { i -> val t = i * 0.1; val q = px(-3.0 + vx * t, 14.0 + vr * t); doubleArrayOf(t, q[0], q[1]) }
        }
        val r = GroundPlane.focalFromTracks(a, b, W, Hh, tracks)!!
        assertEquals("f ${r.first}", f, r.first, 30.0)
    }
}

class EngineGeometryTest {
    @Test
    fun childFromGeometryAndSpeed() {
        val dir = java.nio.file.Files.createTempDirectory("pclos").toFile()
        val log = SessionLog(dir, 15)
        val W = 1280; val Hh = 960; val f = 1000.0; val hc = 6.0; val v0 = 100.0
        fun px(X: Double, R: Double) = doubleArrayOf(W / 2.0 + X * f / R, v0 + f * hc / R)
        // sanash chizig'i: gorizontal (y = 0.5)
        val line = CountLine("p", Pt(0f, 0.5f), Pt(1f, 0.5f), CountLine.Target.PEDESTRIAN)
        val eng = CountingEngine(listOf(line), log, study = StudySetup())
        val people = (0 until 16).map { k -> if (k == 7) 1.20 else 1.70 + 0.05 * kotlin.math.sin(k * 2.1) }
        var frame = 0; val t0 = 1_700_000_000_000L
        for ((k, H) in people.withIndex()) {
            // har kim kameraga qarab 1.4 m/s yuradi, yon tomonda biroz siljiydi (har xil yo'nalish)
            val ang = Math.PI * (0.25 + 0.5 * k / 15.0)
            for (i in 0 until 80) {
                val t = i * 0.1
                val X = -2.0 + 1.4 * kotlin.math.cos(ang) * t; val R = 22.0 - 1.4 * kotlin.math.sin(ang) * t
                val q = px(X, R); val hpx = H * f / R; val wpx = hpx * 0.35
                val box = Box((q[0] - wpx / 2).toFloat(), (q[1] - hpx).toFloat(), (q[0] + wpx / 2).toFloat(), q[1].toFloat())
                eng.process(listOf(Detection(box, Coco.PERSON, 0.9f)), frame, W, Hh, t0 + frame * 100L, null)
                frame++
            }
            frame += 60  // trek tugashi uchun bo'sh kadrlar
            repeat(60) { eng.process(emptyList(), frame - 60 + it, W, Hh, t0 + (frame - 60 + it) * 100L, null) }
        }
        eng.flush()
        val ev = log.eventsSnapshot().filter { it.obj == "piyoda" }
        assertEquals(16, ev.size)
        assertEquals("bolalar: ${ev.map { it.category to it.statureRatio }}", 1, ev.count { it.category == "bola" })
        assertEquals("geometriya", ev.first { it.category == "bola" }.ageSource)
        val hs = ev.mapNotNull { it.heightM }
        assertTrue("bo'ylar $hs", hs.size >= 14)
        val child = ev.first { it.category == "bola" }.heightM!!
        assertEquals(1.20, child, 0.08)
        val sp = ev.mapNotNull { it.speedMs }
        assertTrue("tezliklar $sp", sp.size >= 12 && kotlin.math.abs(StaturePrior.median(sp) - 1.4) < 0.15)
        assertTrue(java.io.File(dir, "piyoda_yurish.csv").readLines().size >= 15)
        assertTrue(java.io.File(dir, "hodisalar.csv").readText().contains("geometriya"))
    }
}

class TrackerTest {
    @Test
    fun hungarianOptimal() {
        val c = arrayOf(doubleArrayOf(4.0, 1.0, 3.0), doubleArrayOf(2.0, 0.0, 5.0), doubleArrayOf(3.0, 2.0, 2.0))
        assertEquals(listOf(1, 0, 2), Hungarian.solve(c).toList())
        val r = arrayOf(doubleArrayOf(1.0, 0.1), doubleArrayOf(0.2, 1.0), doubleArrayOf(0.0, 0.0))
        val s = Hungarian.solve(r)
        assertEquals(3, s.size); assertEquals(2, s.count { it >= 0 })
    }

    @Test
    fun appearanceKeepsIdentityAfterCrossing() {
        // ikki odam bir-birini kesib o'tadi; rang imzosi ularni almashtirmaydi
        val red = Appearance.fromPixels(IntArray(54) { 0xFFCC2222.toInt() })
        val blue = Appearance.fromPixels(IntArray(54) { 0xFF2233CC.toInt() })
        val tr = Tracker()
        var idA = -1; var idB = -1
        for (f in 0 until 40) {
            val xa = 100f + f * 10; val xb = 500f - f * 10
            val dets = listOf(Detection(Box(xa, 100f, xa + 40, 200f), Coco.PERSON, 0.9f), Detection(Box(xb, 100f, xb + 40, 200f), Coco.PERSON, 0.9f))
            tr.update(dets, f, listOf(red, blue))
            if (f == 5) { idA = tr.tracks.minByOrNull { it.box.x1 }!!.id; idB = tr.tracks.maxByOrNull { it.box.x1 }!!.id }
        }
        val a = tr.tracks.first { it.id == idA }; val b = tr.tracks.first { it.id == idB }
        assertTrue("A o'ngga ketdi", a.box.x1 > b.box.x1)
    }

    @Test
    fun genderUsesLargestCrops() {
        val s = listOf(AttrDecide.Sample(Attr(0f, 1f, 0f, 0.45f), 50f), AttrDecide.Sample(Attr(0f, 1f, 0f, 0.48f), 55f),
            AttrDecide.Sample(Attr(0f, 1f, 0f, 0.9f), 150f), AttrDecide.Sample(Attr(0f, 1f, 0f, 0.8f), 120f))
        assertEquals("ayol", AttrDecide.decide(s).gender)
        assertEquals("noaniq", AttrDecide.decide(s.take(2)).gender)  // eng yirigi 60 px dan kichik
    }
}

class MetricsTest {
    private fun tmp(): java.io.File = java.nio.file.Files.createTempDirectory("pclos").toFile()

    @Test
    fun conflictPointPet() {
        val dir = tmp()
        val log = SessionLog(dir, 15)
        val eng = CountingEngine(emptyList(), log, study = StudySetup())
        val W = 1000; val H = 1000; val t0 = 1_700_000_000_000L
        // piyoda x=0.5 da pastdan yuqoriga (0.8 -> 0.3, 0.1/s); mashina y=0.45..0.55 da chapdan o'ngga (0.25/s)
        for (f in 0 until 80) {
            val ts = f / 10.0
            val dets = ArrayList<Detection>()
            val py = (0.8 - 0.1 * ts).toFloat()
            if (ts < 5) dets += Detection(Box(480f, py * H - 100, 520f, py * H), Coco.PERSON, 0.9f)
            if (ts >= 2) {
                val cx = (0.25 * (ts - 2)).toFloat()
                dets += Detection(Box(cx * W - 60, 450f, cx * W + 60, 550f), Coco.CAR, 0.9f)
            }
            eng.process(dets, f, W, H, t0 + (ts * 1000).toLong(), null)
        }
        eng.flush()
        val m = eng.metrics!!
        assertEquals("konfliktlar ${m.conflicts.map { it.pet }}", 1, m.conflicts.size)
        val c = m.conflicts[0]
        assertTrue("pet ${c.pet}", c.pet in 0.7..1.4)
        assertEquals("piyoda oldin", c.order)
        assertTrue("x ${c.x}", c.x in 0.48f..0.52f)
        assertTrue("y ${c.y}", c.y in 0.51f..0.56f)
        assertTrue(m.paths.size >= 2)
        assertTrue(java.io.File(dir, "konfliktlar.csv").readLines().size == 2)
    }

    @Test
    fun waitingCrossingSpeedAndConflict() {
        val dir = tmp()
        val log = SessionLog(dir, 15)
        val cw = Zone("otish", listOf(Pt(0.3f, 0.4f), Pt(0.7f, 0.4f), Pt(0.7f, 0.6f), Pt(0.3f, 0.6f)), Zone.Kind.CROSSWALK)
        val wait = Zone("kutish", listOf(Pt(0.3f, 0.6f), Pt(0.7f, 0.6f), Pt(0.7f, 0.8f), Pt(0.3f, 0.8f)), Zone.Kind.WAIT)
        val setup = StudySetup(crosswalk = cw, waits = listOf(wait), crosswalkLengthM = 5f,
            speedA = CountLine("a", Pt(0.2f, 0f), Pt(0.2f, 1f), CountLine.Target.VEHICLE),
            speedB = CountLine("b", Pt(0.8f, 0f), Pt(0.8f, 1f), CountLine.Target.VEHICLE), speedDistM = 20f)
        val eng = CountingEngine(emptyList(), log, study = setup)
        val W = 1000; val H = 1000; val t0 = 1_700_000_000_000L
        // 10 kadr/s: piyoda 0-4 s kutish joyida turadi (y=0.7), 4-8 s yuqoriga kesib o'tadi (0.6 -> 0.4), keyin chiqadi
        // mashina 8.5-10 s da o'tish joyiga kiradi (PET ~ 0.5-1 s)
        for (f in 0 until 170) {
            val ts = f / 10.0
            val dets = ArrayList<Detection>()
            val py = when { ts < 4 -> 0.7; ts < 8 -> 0.7 - 0.3 * (ts - 4) / 4; else -> 0.4 - 0.02 * (ts - 8) }.toFloat()
            if (ts < 10) dets += Detection(Box(480f, py * H - 100, 520f, py * H), Coco.PERSON, 0.9f)
            if (ts >= 7) {
                val vx = (0.0 + 0.1 * (ts - 7)).toFloat()  // 0.1 kadr/s -> 1 kenglik 10 s
                dets += Detection(Box(vx * W - 60, 440f, vx * W + 60, 500f), Coco.CAR, 0.9f)
            }
            eng.process(dets, f, W, H, t0 + (ts * 1000).toLong(), null)
        }
        eng.flush()
        val m = eng.metrics!!
        assertEquals(1, m.crossTimes.size)
        assertTrue("kutish ${m.waits}", m.waits[0] in 4.6..5.6)
        assertTrue("otish ${m.crossTimes}", m.crossTimes[0] in 2.3..3.0)
        assertTrue("tezlik ${m.walkSpeeds}", m.walkSpeeds[0] in 1.6..2.2)
        assertEquals(1, m.vehSpeeds.size)
        assertTrue("v ${m.vehSpeeds}", m.vehSpeeds[0] in 10.0..14.0) // 20 m / 6 s = 12 km/soat
        val sum = Summary.build(listOf("chorraha" to "test"), log, m, 13.0 / 60)
        Summary.write(dir, sum)
        assertTrue(java.io.File(dir, "xulosa.csv").readText().contains("transport_tezligi_85%"))
        assertTrue(java.io.File(dir, "korsatkichlar.csv").exists())
    }

    @Test
    fun zoneContains() {
        val z = Zone("z", listOf(Pt(0f, 0f), Pt(1f, 0f), Pt(0.5f, 1f)), Zone.Kind.WAIT)
        assertTrue(z.contains(Pt(0.5f, 0.3f)))
        assertTrue(!z.contains(Pt(0.05f, 0.9f)))
    }

    @Test
    fun percentiles() {
        assertEquals(1.5, percentile(listOf(1.0, 2.0), 50.0)!!, 1e-9)
        assertEquals(10.0, percentile((1..10).map { it.toDouble() }, 100.0)!!, 1e-9)
    }
}

class AgeDecideTest {
    private fun s(c: Float, a: Float, e: Float, src: String, h: Float = 100f) =
        AttrDecide.Sample(Attr(c, a, e, 0.2f, src), h)

    @Test fun ageModelSamplesWinOverAttributeHead() {
        // atribut boshi "katta" deydi, yosh modeli "bola" - yosh modeli ustun
        val v = AttrDecide.decide(listOf(s(0.1f, 0.8f, 0.1f, "pa100k"), s(0.6f, 0.3f, 0.1f, "clip"), s(0.1f, 0.85f, 0.05f, "pa100k")))
        assertEquals("bola", v.age)
        assertEquals("yosh_modeli", v.ageSource)
        assertEquals("erkak", v.gender)
    }

    @Test fun tallStatureForbidsChild() {
        val v = AttrDecide.decide(listOf(s(0.5f, 0.3f, 0.2f, "clip")), noChild = true)
        assertEquals("kattalar", v.age)
        assertEquals("yosh_modeli+geometriya", v.ageSource)
    }

    @Test fun fallsBackToAttributeHead() {
        val v = AttrDecide.decide(listOf(s(0.1f, 0.2f, 0.7f, "pa100k")))
        assertEquals("keksa", v.age)
        assertEquals("atribut_modeli", v.ageSource)
    }
}
