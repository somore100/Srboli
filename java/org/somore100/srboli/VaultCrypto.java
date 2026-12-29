// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;

/** AES-256-GCM for the Vault screen (core/vault_crypto.py). No Android classes, so it
 *  can be checked against the computer's side on any Java. */
public class VaultCrypto {
    /** The result, or null when the key is wrong or the data was changed. */
    public static byte[] run(boolean encrypt, byte[] key, byte[] nonce, byte[] data, byte[] aad) {
        try {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(encrypt ? Cipher.ENCRYPT_MODE : Cipher.DECRYPT_MODE,
                   new SecretKeySpec(key, "AES"), new GCMParameterSpec(128, nonce));
            if (aad != null && aad.length > 0) c.updateAAD(aad);
            return c.doFinal(data);
        } catch (javax.crypto.AEADBadTagException e) {
            return null;
        } catch (Exception e) {
            throw new RuntimeException(e);
        }
    }
}
