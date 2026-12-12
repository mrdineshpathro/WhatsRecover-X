package org.warecoverx.companion

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.DocumentsContract
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.documentfile.provider.DocumentFile
import kotlinx.coroutines.*
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

private const val LOCAL = "com.android.externalstorage.documents"
private data class Item(val uri: Uri, val path: String, val length: Long)

class MainActivity : ComponentActivity() {
    private var active: Job? = null
    override fun onStop() {
        active?.cancel()
        super.onStop()
    }

    private suspend fun scan(uri: Uri, progress: (String) -> Unit): List<Item> {
        val root = requireNotNull(DocumentFile.fromTreeUri(this, uri))
        require(root.canRead())
        val queue = ArrayDeque<Pair<DocumentFile, String>>()
        queue.add(root to "")
        val items = mutableListOf<Item>()
        val visited = mutableSetOf<Uri>()
        while (queue.isNotEmpty()) {
            val (folder, prefix) = queue.removeFirst()
            if (!visited.add(folder.uri)) continue
            currentCoroutineContext().ensureActive()
            for (file in folder.listFiles()) {
                currentCoroutineContext().ensureActive()
                val name = requireNotNull(file.name)
                require(name !in listOf(".", "..", "") && name.none { it in "/\\:" })
                val path = prefix + name
                if (file.isDirectory) queue.add(file to "$path/")
                else if (file.isFile) items.add(Item(file.uri, path, file.length()))
            }
            withContext(Dispatchers.Main) { progress("${items.size} files visible") }
        }
        return items
    }

    private suspend fun export(items: List<Item>, dest: Uri, progress: (String) -> Unit) {
        require(dest.authority == LOCAL)
        val id = DocumentsContract.getDocumentId(dest)
        require(items.none { DocumentsContract.getDocumentId(it.uri) == id })
        ZipOutputStream(requireNotNull(contentResolver.openOutputStream(dest, "w")).buffered()).use { zip ->
            val buffer = ByteArray(131072)
            items.forEachIndexed { index, item ->
                currentCoroutineContext().ensureActive()
                zip.putNextEntry(ZipEntry(item.path))
                var total = 0L
                requireNotNull(contentResolver.openInputStream(item.uri)).use { input ->
                    while (true) {
                        currentCoroutineContext().ensureActive()
                        val n = input.read(buffer)
                        if (n < 0) break
                        zip.write(buffer, 0, n)
                        total += n
                    }
                }
                require(total == item.length)
                zip.closeEntry()
                withContext(Dispatchers.Main) { progress("Copied ${index + 1} / ${items.size}") }
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val prefs = getPreferences(MODE_PRIVATE)
        setContent {
            val scope = rememberCoroutineScope()
            var selected by remember { mutableStateOf(contentResolver.persistedUriPermissions.firstOrNull { it.isReadPermission && it.uri.authority == LOCAL }?.uri) }
            var items by remember { mutableStateOf(emptyList<Item>()) }
            var consent by remember { mutableStateOf(false) }
            var busy by remember { mutableStateOf(false) }
            var status by remember { mutableStateOf("Ready") }
            var last by remember { mutableStateOf(prefs.getString("last", "No exports")) }
            fun work(block: suspend () -> String) {
                busy = true
                active = scope.launch {
                    try { status = block() }
                    catch (e: Exception) { status = "Stopped: ${e.javaClass.simpleName}. Discard any partial ZIP." }
                    finally { busy = false }
                }
            }
            val choose = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
                if (uri != null && uri.authority == LOCAL) {
                    try {
                        contentResolver.takePersistableUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
                        selected = uri
                        status = "Read access granted"
                    } catch (_: SecurityException) { status = "Read access denied" }
                } else status = "Select a folder on internal or SD storage only"
            }
            val create = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri ->
                if (uri != null) work {
                    withContext(Dispatchers.IO) { export(items, uri) { status = it } }
                    last = "${java.util.Date()} • ${items.size} files"
                    prefs.edit().putString("last", last).apply()
                    "Saved. Use USB File transfer to copy the archive."
                }
            }
            MaterialTheme(colorScheme = darkColorScheme(primary = Color(0xFF48E8AD))) {
                Surface(Modifier.fillMaxSize()) {
                    Column(Modifier.safeDrawingPadding().verticalScroll(rememberScrollState()).padding(24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
                        Text("WA-RecoverX", style = MaterialTheme.typography.headlineLarge)
                        Text("Choose your own WhatsApp or WhatsApp Business folder under Android/media. All visible files in the chosen tree are included. No decryption, no uploads. A ZIP is not encrypted. Keep this screen open during transfers.")
                        Row { Checkbox(consent, { consent = it }, enabled = !busy); Text("I am authorized to access these files") }
                        Text(selected?.let { DocumentsContract.getTreeDocumentId(it) } ?: "No folder selected")
                        Button({ choose.launch(null) }, enabled = selected == null && consent && !busy) { Text("Grant folder access") }
                        Button({
                            items = emptyList()
                            work {
                                items = withContext(Dispatchers.IO) { scan(requireNotNull(selected)) { status = it } }
                                val backups = items.count { Regex("\\.crypt[0-9]*$", RegexOption.IGNORE_CASE).containsMatchIn(it.path) }
                                val media = items.count { it.path.substringAfterLast('.').lowercase() in listOf("jpg","webp","mp4","opus","png","mp3","ogg") }
                                "${items.size} visible files • $media media • $backups encrypted backups"
                            }
                        }, enabled = consent && selected != null && !busy) { Text("Scan selected folder") }
                        Button({ create.launch("WA-RecoverX.zip") }, enabled = consent && items.isNotEmpty() && !busy) { Text("Save new local ZIP") }
                        if (busy) Button({ active?.cancel() }) { Text("Cancel") }
                        Text(status)
                        OutlinedButton({
                            try {
                                contentResolver.releasePersistableUriPermission(requireNotNull(selected), Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                selected = null; items = emptyList(); consent = false; status = "Persisted access released"
                            } catch (_: SecurityException) { status = "Check storage permissions in Android settings" }
                        }, enabled = selected != null && !busy) { Text("Release access") }
                        Text("Last export: $last")
                        Text("Connect USB, unlock the phone and select File transfer. Copy the ZIP to your computer, then unpack into an empty folder and scan that folder.")
                    }
                }
            }
        }
    }
}
