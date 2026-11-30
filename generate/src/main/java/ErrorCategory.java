import com.typesafe.config.ConfigException;

/**
 * Lightbend 1.4.10's exceptions as the error categories of docs/resolution-model.md §0. This is the
 * one place in xx.hocon that maps a Lightbend exception to a category. Every generator that writes an
 * expected error (the .error sidecars, the legacy -expected-error.json, the deferred-resolution
 * scenarios) and the differential harness use it.
 *
 * <pre>
 *   ParseError   ← ConfigException.Parse, BadPath, IO (load-time failures, a missing required include among them)
 *   CycleError   ← ConfigException.UnresolvedSubstitution whose detail says "was part of a cycle"
 *   ResolveError ← any other ConfigException.UnresolvedSubstitution
 *   NotResolved  ← ConfigException.NotResolved
 *   TypeError    ← ConfigException.WrongType
 * </pre>
 *
 * Anything else has no category: {@link #of} returns null. That includes BugOrBroken (Lightbend's
 * internal-invariant crash), Missing (a getter's absent path) and any Throwable that is not a
 * ConfigException. A caller decides what no category means for it; nothing falls back to a category.
 * ResolutionLimit (§10.3) is o3co's own and never comes from Lightbend.
 */
final class ErrorCategory {

    static final String PARSE = "ParseError";
    static final String RESOLVE = "ResolveError";
    static final String CYCLE = "CycleError";
    static final String NOT_RESOLVED = "NotResolved";
    static final String TYPE = "TypeError";
    static final String RESOLUTION_LIMIT = "ResolutionLimit";

    /** The §0 categories, in the order §0 lists them. */
    static final java.util.List<String> ALL =
        java.util.List.of(CYCLE, RESOLVE, TYPE, NOT_RESOLVED, RESOLUTION_LIMIT, PARSE);

    /** The category of a Lightbend exception, or null when it has none. */
    static String of(Throwable e) {
        // Most specific first: UnresolvedSubstitution extends Parse, and NotResolved extends BugOrBroken.
        if (e instanceof ConfigException.UnresolvedSubstitution) {
            return detail((ConfigException) e).contains(" was part of a cycle") ? CYCLE : RESOLVE;
        }
        if (e instanceof ConfigException.NotResolved) return NOT_RESOLVED;
        if (e instanceof ConfigException.WrongType) return TYPE;
        if (e instanceof ConfigException.Parse
                || e instanceof ConfigException.BadPath
                || e instanceof ConfigException.IO) {
            return PARSE;
        }
        return null;
    }

    /** The category, or {@code Unmapped(<SimpleClassName>)} when there is none: a label that equals no category. */
    static String label(Throwable e) {
        String c = of(e);
        return c != null ? c : "Unmapped(" + e.getClass().getSimpleName() + ")";
    }

    /**
     * The message without the origin Lightbend puts in front of it ({@code <origin description>: }). The
     * origin is a file path, which may itself contain "cycle" (subst-removed-target/rq09-optional-cycle.conf).
     */
    static String detail(ConfigException e) {
        String msg = e.getMessage() != null ? e.getMessage() : "";
        if (e.origin() != null) {
            String prefix = e.origin().description() + ": ";
            if (msg.startsWith(prefix)) return msg.substring(prefix.length());
        }
        return msg;
    }

    private ErrorCategory() {}
}
