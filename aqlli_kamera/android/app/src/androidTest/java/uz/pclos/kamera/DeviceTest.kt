package uz.pclos.kamera

import android.Manifest
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Rect
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.rule.GrantPermissionRule
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Telefonda (emulyatorda) haqiqiy modellar va oynalar bilan tekshiruv. */
@RunWith(AndroidJUnit4::class)
class DeviceTest {
    @get:Rule val perms: GrantPermissionRule = GrantPermissionRule.grant(
        Manifest.permission.CAMERA, Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)

    private val ctx get() = ApplicationProvider.getApplicationContext<android.content.Context>()
    private fun testImg(name: String): Bitmap =
        InstrumentationRegistry.getInstrumentation().context.assets.open(name).use { BitmapFactory.decodeStream(it)!! }

    @Test fun allModelsLoad() {
        Detector(ctx).close()
        for (acc in listOf(false, true)) {
            val a = AttrClassifier.createOrNull(ctx, accurate = acc)
            assertNotNull("atribut modeli: ${AttrClassifier.lastError}", a)
            assertTrue("yosh modeli yuklanmadi: ${AgeClassifier.lastError} / ${a!!.name}", a.name.contains("PE-Core"))
            a.close()
        }
    }

    @Test fun ageModelRunsOnPerson() {
        val det = Detector(ctx)
        val attr = AttrClassifier.createOrNull(ctx, accurate = true)!!
        for (n in listOf("bola.jpg", "katta.jpg")) {
            val img = testImg(n)
            val p = det.detect(img).filter { it.cls == 0 }.maxByOrNull { it.box.h }
            assertNotNull("$n: odam topilmadi", p)
            val t0 = System.currentTimeMillis()
            val a = attr.classify(img, p!!.box)!!
            android.util.Log.i("DeviceTest", "$n -> bola ${a.child} katta ${a.adult} keksa ${a.elderly} ayol ${a.female} " +
                "manba ${a.ageSrc} ${System.currentTimeMillis() - t0} ms")
            assertEquals("clip", a.ageSrc)
            assertEquals(1f, a.child + a.adult + a.elderly, 0.01f)
        }
        attr.close(); det.close()
    }

    /** To'liq zanjir: kadrlar -> aniqlash -> kuzatish -> sanash -> fayllar (video tahlilidagi kabi). */
    @Test fun fullPipelineWritesResults() {
        val person = testImg("katta.jpg")
        val ph = 420; val pw = person.width * ph / person.height
        val cfg = RunConfig("test", 1, 10, 0.35f, RunConfig.MODE_BOTH, false, 6f, null, LinkedHashMap(), tile = true)
        val setup = SiteSetup(ctx, cfg.site, cfg.mode)
        val dir = File(ctx.getExternalFilesDir(null), "PCLOS_Kamera/devicetest").apply { deleteRecursively() }
        val an = Analyzer(Detector(ctx), AttrClassifier.createOrNull(ctx, accurate = true), cfg, setup, dir, "test", 10, tile = true, annotate = true)
        an.writeInfo(null)
        val t0 = 1_700_000_000_000L
        for (k in 0 until 40) {
            val f = Bitmap.createBitmap(1280, 720, Bitmap.Config.ARGB_8888)
            val c = Canvas(f); c.drawColor(Color.GRAY)
            val x = 50 + k * 28
            c.drawBitmap(person, null, Rect(x, 720 - ph - 40, x + pw, 720 - 40), null)
            an.process(f, t0 + k * 100L)
        }
        an.finish()
        val files = dir.walkTopDown().filter { it.isFile }.map { it.name }.toList()
        android.util.Log.i("DeviceTest", "fayllar: $files")
        assertTrue(files.toString(), "hodisalar.csv" in files)
        assertTrue(files.toString(), files.any { it.endsWith(".mp4") })
    }

    @Test fun screensOpenWithoutCrash() {
        ActivityScenario.launch(MainActivity::class.java).use { Thread.sleep(1500) }
        val cfg = RunConfig("test", 15, 10, 0.35f, RunConfig.MODE_BOTH, false, null, null, LinkedHashMap())
        for (cls in listOf(CountActivity::class.java, VideoActivity::class.java)) {
            val i = Intent(ctx, cls).also { cfg.put(it) }
            ActivityScenario.launch<android.app.Activity>(i).use { Thread.sleep(6000) }
        }
    }
}
