// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.app.Activity;
import android.content.Context;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.CancellationSignal;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import java.security.KeyStore;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Unlocking the Vault with a fingerprint (core/vault_bio.py). A copy of the vault's key is
 * encrypted with a key that lives in Android's keystore and only works right after the
 * fingerprint reader said yes. Adding a new finger to the phone makes it useless, and the
 * password is needed again. Python polls state() for the answer.
 */
public class VaultBiometric {
    private static volatile String state = "";      // "waiting", "ok" or why not
    private static volatile byte[] result;

    /** "" when a fingerprint can unlock on this phone, else why not. */
    public static String problem(Activity a) {
        if (Build.VERSION.SDK_INT < 28) return "It needs Android 9 or newer.";
        try {
            key("srboli_vault_probe");                 // fails when no finger is enrolled
            remove("srboli_vault_probe");
            return "";
        } catch (Exception e) {
            Throwable why = e.getCause() != null ? e.getCause() : e;
            return String.valueOf(why.getMessage());
        }
    }

    public static boolean enabled(Context c, String vault) {
        return prefs(c).contains(vault);
    }

    public static void disable(Context c, String vault) {
        prefs(c).edit().remove(vault).apply();
        remove("srboli_vault_" + vault);
    }

    public static String state() {
        return state;
    }

    /** The unlocked key, once: it is forgotten here. */
    public static byte[] take() {
        byte[] out = result;
        result = null;
        state = "";
        return out;
    }

    public static void enable(final Activity a, final String vault, final byte[] master) throws Exception {
        remove("srboli_vault_" + vault);
        final Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key("srboli_vault_" + vault));
        ask(a, "Turn on fingerprint unlock", cipher, new Use() {
            public void use(Cipher c) throws Exception {
                String stored = text(c.getIV()) + ":" + text(c.doFinal(master));
                prefs(a).edit().putString(vault, stored).apply();
            }
        });
    }

    public static void unlock(final Activity a, final String vault) throws Exception {
        final String[] part = prefs(a).getString(vault, ":").split(":");
        KeyStore store = store();
        SecretKey key = (SecretKey) store.getKey("srboli_vault_" + vault, null);
        if (part.length != 2 || key == null) throw new IllegalStateException("not turned on");
        final Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key,
                    new GCMParameterSpec(128, Base64.decode(part[0], Base64.NO_WRAP)));
        ask(a, "Unlock the vault", cipher, new Use() {
            public void use(Cipher c) throws Exception {
                result = c.doFinal(Base64.decode(part[1], Base64.NO_WRAP));
            }
        });
    }

    private interface Use {
        void use(Cipher c) throws Exception;
    }

    private static void ask(final Activity a, final String title, final Cipher cipher, final Use use) {
        state = "waiting";
        result = null;
        a.runOnUiThread(new Runnable() {
            public void run() {
                try {
                    BiometricPrompt prompt = new BiometricPrompt.Builder(a)
                            .setTitle(title)
                            .setNegativeButton("Use password", a.getMainExecutor(),
                                    new DialogInterface.OnClickListener() {
                                        public void onClick(DialogInterface d, int w) {
                                            state = "Use the password.";
                                        }
                                    })
                            .build();
                    prompt.authenticate(new BiometricPrompt.CryptoObject(cipher),
                            new CancellationSignal(), a.getMainExecutor(),
                            new BiometricPrompt.AuthenticationCallback() {
                                @Override
                                public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r) {
                                    try {
                                        use.use(r.getCryptoObject().getCipher());
                                        state = "ok";
                                    } catch (Exception e) {
                                        state = "That did not work. Use the password.";
                                    }
                                }

                                @Override
                                public void onAuthenticationError(int code, CharSequence why) {
                                    state = why.toString();
                                }
                            });
                } catch (Exception e) {
                    state = "The fingerprint reader could not be used.";
                }
            }
        });
    }

    private static SecretKey key(String alias) throws Exception {
        KeyGenerator make = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        make.init(new KeyGenParameterSpec.Builder(alias,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setUserAuthenticationRequired(true)
                .build());
        return make.generateKey();
    }

    private static KeyStore store() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        return store;
    }

    private static void remove(String alias) {
        try {
            store().deleteEntry(alias);
        } catch (Exception e) {
            // nothing stored under that name
        }
    }

    private static String text(byte[] b) {
        return Base64.encodeToString(b, Base64.NO_WRAP);
    }

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("srboli_vault", Context.MODE_PRIVATE);
    }
}
