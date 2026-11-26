package com.advantagepro.vpnallocation;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** Same password rules as the PC software (plain Java, so it can be tested on a PC).
 *  - staff passwords: PBKDF2-HMAC-SHA256 (services/user_service.py)
 *  - machine passwords "shk1:": HMAC-SHA256 stream + tag (services/secret_store.py) */
final class Secrets {
    private Secrets() {}

    static String hex(byte[] b) {
        StringBuilder sb = new StringBuilder();
        for (byte x : b) sb.append(String.format("%02x", x & 0xff));
        return sb.toString();
    }

    static byte[] fromHex(String h) {
        byte[] out = new byte[h.length() / 2];
        for (int i = 0; i < out.length; i++) out[i] = (byte) Integer.parseInt(h.substring(i * 2, i * 2 + 2), 16);
        return out;
    }

    static byte[] hmac(byte[] key, byte[] data) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key.length == 0 ? new byte[64] : key, "HmacSHA256"));
        return mac.doFinal(data);
    }

    static String pbkdf2(String password, String saltHex, int iterations) throws Exception {
        byte[] pw = password.getBytes(StandardCharsets.UTF_8);
        Mac mac = Mac.getInstance("HmacSHA256");
        // An empty HMAC key is the same as 64 zero bytes (Java refuses an empty key).
        mac.init(new SecretKeySpec(pw.length == 0 ? new byte[64] : pw, "HmacSHA256"));
        byte[] salt = fromHex(saltHex);
        byte[] block = new byte[salt.length + 4];
        System.arraycopy(salt, 0, block, 0, salt.length);
        block[salt.length + 3] = 1;
        byte[] u = mac.doFinal(block);
        byte[] t = u.clone();
        for (int i = 1; i < iterations; i++) {
            u = mac.doFinal(u);
            for (int j = 0; j < t.length; j++) t[j] ^= u[j];
        }
        return hex(t);
    }

    /** Same output format as secret_store.shared_encrypt: nonce(16) + ciphertext + tag(16). */
    static byte[] sharedEncrypt(String text, String secret) throws Exception {
        byte[] data = text.getBytes(StandardCharsets.UTF_8);
        byte[] nonce = new byte[16];
        new java.security.SecureRandom().nextBytes(nonce);
        byte[] master = MessageDigest.getInstance("SHA-256")
                .digest(("vpn-allocation-shared:" + secret).getBytes(StandardCharsets.UTF_8));
        byte[] encKey = hmac(master, "enc".getBytes(StandardCharsets.UTF_8));
        byte[] macKey = hmac(master, "mac".getBytes(StandardCharsets.UTF_8));
        byte[] out = new byte[16 + data.length + 16];
        System.arraycopy(nonce, 0, out, 0, 16);
        for (int block = 0, pos = 0; pos < data.length; block++) {
            byte[] ctr = new byte[20];
            System.arraycopy(nonce, 0, ctr, 0, 16);
            ctr[16] = (byte) (block >>> 24);
            ctr[17] = (byte) (block >>> 16);
            ctr[18] = (byte) (block >>> 8);
            ctr[19] = (byte) block;
            byte[] ks = hmac(encKey, ctr);
            for (int i = 0; i < 32 && pos < data.length; i++, pos++) out[16 + pos] = (byte) (data[pos] ^ ks[i]);
        }
        byte[] nonceCt = new byte[16 + data.length];
        System.arraycopy(out, 0, nonceCt, 0, nonceCt.length);
        byte[] tag = hmac(macKey, nonceCt);
        System.arraycopy(tag, 0, out, 16 + data.length, 16);
        return out;
    }

    /** raw = base64-decoded text after "shk1:". Returns "" for a wrong key. */
    static String sharedDecrypt(byte[] raw, String secret) throws Exception {
        int n = raw.length - 32;
        if (n < 0) return "";
        byte[] master = MessageDigest.getInstance("SHA-256")
                .digest(("vpn-allocation-shared:" + secret).getBytes(StandardCharsets.UTF_8));
        byte[] encKey = hmac(master, "enc".getBytes(StandardCharsets.UTF_8));
        byte[] macKey = hmac(master, "mac".getBytes(StandardCharsets.UTF_8));
        byte[] nonceCt = new byte[16 + n];
        System.arraycopy(raw, 0, nonceCt, 0, 16 + n);
        byte[] want = hmac(macKey, nonceCt);
        int diff = 0;
        for (int i = 0; i < 16; i++) diff |= want[i] ^ raw[16 + n + i];
        if (diff != 0) return "";
        byte[] out = new byte[n];
        for (int block = 0, pos = 0; pos < n; block++) {
            byte[] ctr = new byte[20];
            System.arraycopy(raw, 0, ctr, 0, 16);
            ctr[16] = (byte) (block >>> 24);
            ctr[17] = (byte) (block >>> 16);
            ctr[18] = (byte) (block >>> 8);
            ctr[19] = (byte) block;
            byte[] ks = hmac(encKey, ctr);
            for (int i = 0; i < 32 && pos < n; i++, pos++) out[pos] = (byte) (raw[16 + pos] ^ ks[i]);
        }
        return new String(out, StandardCharsets.UTF_8);
    }
}
