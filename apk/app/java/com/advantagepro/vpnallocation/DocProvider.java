package com.advantagepro.vpnallocation;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.util.List;

/** Hands files to WhatsApp / Gmail / Excel / Drive:
 *    content://AUTHORITY/<name>.docx        VPN documents from assets/docs
 *    content://AUTHORITY/share/<name>       files the app just made (Excel exports) */
public class DocProvider extends ContentProvider {
    static final String AUTHORITY = "com.advantagepro.vpnallocation.docs";

    @Override
    public boolean onCreate() { return true; }

    static boolean safe(String name) {
        return name != null && !name.isEmpty() && !name.contains("/") && !name.contains("\\") && !name.contains("..");
    }

    static File shareDir(android.content.Context c) {
        File d = new File(c.getCacheDir(), "share");
        d.mkdirs();
        return d;
    }

    private File file(Uri uri) throws FileNotFoundException {
        List<String> seg = uri.getPathSegments();
        if (seg.size() == 2 && "share".equals(seg.get(0)) && safe(seg.get(1))) {
            File f = new File(shareDir(getContext()), seg.get(1));
            if (!f.exists()) throw new FileNotFoundException("Missing file");
            return f;
        }
        String name = uri.getLastPathSegment();
        if (seg.size() != 1 || !safe(name) || !name.endsWith(".docx")) throw new FileNotFoundException("Unknown document");
        File out = new File(getContext().getCacheDir(), name);
        if (!out.exists()) {
            try (InputStream in = getContext().getAssets().open("docs/" + name);
                 FileOutputStream os = new FileOutputStream(out)) {
                byte[] b = new byte[16384];
                int n;
                while ((n = in.read(b)) > 0) os.write(b, 0, n);
            } catch (Exception e) {
                out.delete();
                throw new FileNotFoundException("VPN document missing: " + name);
            }
        }
        return out;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        return ParcelFileDescriptor.open(file(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection, String[] args, String sort) {
        MatrixCursor c = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        try {
            File f = file(uri);
            c.addRow(new Object[]{f.getName(), f.length()});
        } catch (FileNotFoundException e) {
            // empty cursor
        }
        return c;
    }

    static String mime(String name) {
        String n = name.toLowerCase();
        if (n.endsWith(".docx")) return MainActivity.DOC_MIME;
        if (n.endsWith(".xlsx")) return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
        if (n.endsWith(".pdf")) return "application/pdf";
        if (n.endsWith(".csv")) return "text/csv";
        return "application/octet-stream";
    }

    @Override
    public String getType(Uri uri) { return mime(uri.getLastPathSegment() == null ? "" : uri.getLastPathSegment()); }

    @Override
    public Uri insert(Uri uri, ContentValues values) { return null; }

    @Override
    public int delete(Uri uri, String selection, String[] args) { return 0; }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] args) { return 0; }
}
