/*
 * Sealed-build helper (not part of upstream Netty, not packaged in any artifact).
 * A JUnit Platform listener that records, for every test aborted by a failed
 * assumption, the source location of the assume* call, so the CI skip report can
 * name the condition that skipped it instead of JUnit's generic
 * "assumption is not true". It only observes; it never changes a test outcome.
 */
package seal.skipreport;

import org.junit.platform.engine.TestExecutionResult;
import org.junit.platform.engine.TestSource;
import org.junit.platform.engine.support.descriptor.ClassSource;
import org.junit.platform.engine.support.descriptor.MethodSource;
import org.junit.platform.launcher.TestExecutionListener;
import org.junit.platform.launcher.TestIdentifier;

import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.nio.charset.StandardCharsets;

public class SkipReasonListener implements TestExecutionListener {

    @Override
    public void executionFinished(TestIdentifier id, TestExecutionResult result) {
        if (result.getStatus() != TestExecutionResult.Status.ABORTED) {
            return;
        }
        try {
            String cls = "";
            String method = "*";
            TestSource source = id.getSource().orElse(null);
            if (source instanceof MethodSource) {
                cls = ((MethodSource) source).getClassName();
                method = ((MethodSource) source).getMethodName();
            } else if (source instanceof ClassSource) {
                cls = ((ClassSource) source).getClassName();
            }
            String where = "";
            String message = "";
            Throwable t = result.getThrowable().orElse(null);
            if (t != null) {
                message = String.valueOf(t.getMessage());
                for (StackTraceElement e : t.getStackTrace()) {
                    if (e.getClassName().startsWith("io.netty.") && e.getFileName() != null) {
                        where = e.getClassName() + "|" + e.getFileName() + "|" + e.getLineNumber();
                        break;
                    }
                }
            }
            String line = cls + "\t" + method + "\t" + where + "\t"
                    + message.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ') + "\n";
            synchronized (SkipReasonListener.class) {
                try (Writer w = new OutputStreamWriter(
                        new FileOutputStream("target/skip-reasons.txt", true), StandardCharsets.UTF_8)) {
                    w.write(line);
                }
            }
        } catch (Throwable ignore) {
            // Reporting only: never let the listener affect the test run.
        }
    }
}
