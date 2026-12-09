package dev.zipagent.probe;

/**
 * The checks themselves, in libzipagent_probe.so: the same Rust code that
 * runs as the zipagent-probe command over adb shell.
 */
final class Native {
    static {
        System.loadLibrary("zipagent_probe");
    }

    private Native() {}

    /**
     * Runs one command line. The arguments are read from argsFd, one per
     * line, and the result lines are written to outFd. Both descriptors stay
     * the caller's to close. Returns the command's exit code.
     */
    static native int run(int argsFd, int outFd);
}
