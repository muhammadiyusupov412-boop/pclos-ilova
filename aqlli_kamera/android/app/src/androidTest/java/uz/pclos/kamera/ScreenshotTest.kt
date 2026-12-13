package uz.pclos.kamera

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.graphics.Bitmap
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.ScrollView
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.rule.GrantPermissionRule
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Qo'llanma va video uchun haqiqiy ekran rasmlari (files/shots/ ga yoziladi). */
@RunWith(AndroidJUnit4::class)
class ScreenshotTest {
    @get:Rule val perms: GrantPermissionRule = GrantPermissionRule.grant(
        Manifest.permission.CAMERA, Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION)

    private val ctx get() = ApplicationProvider.getApplicationContext<android.content.Context>()
    private val inst get() = InstrumentationRegistry.getInstrumentation()
    private val dir by lazy { File(ctx.filesDir, "shots").apply { mkdirs() } }

    private fun shot(name: String) {
        inst.waitForIdleSync(); Thread.sleep(700)
        val b: Bitmap = inst.uiAutomation.takeScreenshot() ?: return
        File(dir, "$name.png").outputStream().use { b.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    private fun findScroll(v: View): ScrollView? {
        if (v is ScrollView) return v
        if (v is ViewGroup) for (i in 0 until v.childCount) findScroll(v.getChildAt(i))?.let { return it }
        return null
    }

    @Test fun captureScreens() {
        ActivityScenario.launch(MainActivity::class.java).use { sc ->
            sc.onActivity { a ->
                a.findViewById<EditText>(R.id.site).setText("Amir Temur – Navoiy")
                a.findViewById<EditText>(R.id.cwlen)?.setText("14")
                a.currentFocus?.clearFocus()
            }
            Thread.sleep(1500)
            shot("01_bosh")
            var sv: ScrollView? = null
            sc.onActivity { a -> sv = findScroll(a.window.decorView) }
            val s = sv
            if (s != null) {
                for (k in 1..5) {
                    var moved = false
                    sc.onActivity { _ ->
                        val before = s.scrollY
                        s.scrollTo(0, before + (s.height * 0.8).toInt())
                        moved = s.scrollY != before
                    }
                    if (!moved) break
                    shot("0${k + 1}_bosh_pastga$k")
                }
            }
        }
        val cfg = RunConfig("Amir Temur – Navoiy", 15, 10, 0.35f, RunConfig.MODE_BOTH, false, 14f, null, LinkedHashMap())
        ActivityScenario.launch<Activity>(Intent(ctx, CountActivity::class.java).also { cfg.put(it) }).use { sc ->
            Thread.sleep(9000)
            shot("10_kamera")
            sc.onActivity { a -> a.findViewById<View>(R.id.btnSetup).performClick() }
            Thread.sleep(1200)
            shot("11_sozlash_menyu")
            inst.uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK)
            Thread.sleep(800)
            sc.onActivity { a -> a.findViewById<View>(R.id.btnStart).performClick() }
            Thread.sleep(8000)
            shot("12_kamera_yozilmoqda")
            sc.onActivity { a -> a.findViewById<View>(R.id.btnStart).performClick() }
            Thread.sleep(3000)
        }
        ActivityScenario.launch<Activity>(Intent(ctx, VideoActivity::class.java).also { cfg.put(it) }).use { _ ->
            Thread.sleep(4000)
            shot("20_video_tanlash")
            inst.uiAutomation.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_BACK)
            Thread.sleep(2000)
            shot("21_video_oyna")
        }
        ActivityScenario.launch(MainActivity::class.java).use { sc ->
            Thread.sleep(1500)
            var sv: ScrollView? = null
            sc.onActivity { a -> sv = findScroll(a.window.decorView); sv?.fullScroll(View.FOCUS_DOWN) }
            shot("30_kuzatuvlar")
        }
    }
}
