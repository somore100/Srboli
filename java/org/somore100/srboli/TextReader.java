// SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
// SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
package org.somore100.srboli;

import android.content.Context;
import android.net.Uri;

import com.google.android.gms.tasks.Tasks;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.Text;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.TextRecognizer;
import com.google.mlkit.vision.text.latin.TextRecognizerOptions;

import java.io.File;

/** The text in a picture, read on the phone itself (no internet). core/ocr_core.py calls it. */
public class TextReader {
    /** source is a file path or a content:// address. Never call on the main thread. */
    public static String read(Context context, String source) throws Exception {
        Uri uri = source.startsWith("content:") ? Uri.parse(source) : Uri.fromFile(new File(source));
        InputImage image = InputImage.fromFilePath(context, uri);   // turns it the right way up
        TextRecognizer recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS);
        try {
            Text text = Tasks.await(recognizer.process(image));
            StringBuilder out = new StringBuilder();
            for (Text.TextBlock block : text.getTextBlocks()) {
                if (out.length() > 0) out.append("\n\n");
                out.append(block.getText());
            }
            return out.toString();
        } finally {
            recognizer.close();
        }
    }
}
