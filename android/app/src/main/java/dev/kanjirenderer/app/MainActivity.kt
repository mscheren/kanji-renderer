package dev.kanjirenderer.app

import android.annotation.SuppressLint
import android.content.Intent
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.ProgressBar
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import com.chaquo.python.PyException
import java.util.concurrent.Executors

/** Shows the web app, which runs in this process, in a WebView. */
class MainActivity : ComponentActivity() {
    private lateinit var container: FrameLayout
    private lateinit var web: WebView
    private lateinit var store: SettingsStore
    private var origin: String? = null
    private var fragment: String? = null

    private val settings = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        when {
            result.resultCode == RESULT_OK -> startServer(restart = true)
            store.apiKey == null -> finish()  // first start, left without a key
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        store = SettingsStore(this)
        fragment = savedInstanceState?.getString(FRAGMENT)
        container = FrameLayout(this).apply { padForSystemBarsAndKeyboard() }
        setContentView(container)
        web = createWebView()
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() = goBack()
        })
        if (store.apiKey != null) startServer() else if (savedInstanceState == null) openSettings()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString(FRAGMENT, web.url?.substringAfter('#', ""))
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }

    @SuppressLint("SetJavaScriptEnabled")  // only pages of the app's own server are loaded
    private fun createWebView() = WebView(this).apply {
        settings.javaScriptEnabled = true
        settings.domStorageEnabled = true
        settings.allowFileAccess = false
        settings.allowContentAccess = false
        webChromeClient = FileChooser(this@MainActivity).also { it.deleteOldPhotos() }
        webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val url = request.url.toString()
                if (url == SETTINGS_URL) openSettings()
                return origin == null || !url.startsWith(origin!!)
            }
        }
    }

    private fun openSettings() = settings.launch(Intent(this, SettingsActivity::class.java))

    private fun startServer(restart: Boolean = false) {
        val apiKey = store.apiKey ?: return openSettings()
        val options = store.options()
        show(ProgressBar(this), FrameLayout.LayoutParams.WRAP_CONTENT)
        worker.execute {
            try {
                if (restart) PythonServer.stop()
                val address = PythonServer.start(applicationContext, apiKey, options)
                runOnUiThread { if (!isDestroyed) open(address) }
            } catch (e: PyException) {
                runOnUiThread { if (!isDestroyed) showError(e) }
            }
        }
    }

    private fun open(address: PythonServer.Address) {
        origin = address.url
        val cookie = "kr_token=${address.token}; HttpOnly; SameSite=Strict; Path=/"
        CookieManager.getInstance().setCookie(address.url, cookie) {
            show(web, FrameLayout.LayoutParams.MATCH_PARENT)
            web.loadUrl(if (fragment.isNullOrEmpty()) address.url else "${address.url}#$fragment")
            fragment = null
        }
    }

    private fun showError(error: PyException) {
        show(
            TextView(this).apply {
                text = getString(R.string.start_failed, error.message)
                setTextIsSelectable(true)
                setPadding(48, 48, 48, 48)
            },
            FrameLayout.LayoutParams.MATCH_PARENT,
        )
    }

    private fun show(view: View, size: Int) {
        container.removeAllViews()
        container.addView(view, FrameLayout.LayoutParams(size, size, Gravity.CENTER))
    }

    /** The page closes its sheet, drawer or analysis (static/js/back.js); with nothing left the app closes. */
    private fun goBack() {
        web.evaluateJavascript("window.kanjiRenderer ? window.kanjiRenderer.back() : false") { handled ->
            if (handled != "true") finish()
        }
    }

    private companion object {
        const val SETTINGS_URL = "kanji-renderer://settings"
        const val FRAGMENT = "fragment"

        // One thread for all activity instances: start and stop never overlap
        val worker = Executors.newSingleThreadExecutor()!!
    }
}
