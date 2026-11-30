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

    /** A category the reference model gives where Lightbend's differs or is missing, and why. */
    record ModelCategory(String category, String reason) {}

    /**
     * The fixtures whose expected category is the reference model's, not Lightbend's: resolution-model §0
     * makes the model the contract. Keyed by the fixture's path under testdata/. Only two reasons qualify:
     * Lightbend's exception has no category (it crashed), or Lightbend gives the other of a pair it does not
     * reliably tell apart (lbStatus {@code agrees-except-category}: a cycle, an unresolved substitution,
     * NotResolved). The generators refuse an entry where Lightbend's category equals the model's, and
     * {@code make generate-model-check} checks every entry against the model and against this list, so the
     * list cannot hold anything else.
     */
    static final java.util.Map<String, ModelCategory> MODEL_CATEGORIES = java.util.Map.of(
        "hocon/resolution-model/rv095-rv-xd1.conf", new ModelCategory(CYCLE,
            "agrees-except-category: `foo : \"x \"${foo.a}` re-enters `foo` (§6.2); Lightbend reports the"
            + " re-entry as an unresolved substitution (xx.hocon#153)"),
        "harvested/pushcorn-hocon-parser/object-6.error/test.conf", new ModelCategory(TYPE,
            "Lightbend crashes (BugOrBroken) on `+=` onto a non-list (`vh = 3`); the model rejects it as a"
            + " WrongType (see object-7/test.divergence.md)"),
        "harvested/pushcorn-hocon-parser/object-7/test.conf", new ModelCategory(TYPE,
            "Lightbend crashes (BugOrBroken) on `+=` onto a non-list (`vh = null`); the model rejects it as a"
            + " WrongType (see test.divergence.md)")
    );

    /**
     * The text of a .error sidecar (docs/fixture-conventions.md "Sidecar format") for the fixture at
     * {@code fixture} (its path under testdata/):
     * <pre>
     *   Exception class: &lt;fqcn&gt;
     *   Category: &lt;§0 category&gt;
     *   [Category source: o3co reference model; Lightbend's category: &lt;category or none&gt; (&lt;reason&gt;)]
     *   Message: &lt;exception message verbatim&gt;
     * </pre>
     * The Category source line is there only for a MODEL_CATEGORIES entry. Throws when the fixture has no
     * category (Lightbend's exception has none and there is no entry), or when an entry's category is
     * Lightbend's own (the entry must go).
     */
    static String sidecar(String fixture, Throwable e) {
        String lightbend = of(e);
        ModelCategory model = MODEL_CATEGORIES.get(fixture);
        if (model != null && model.category().equals(lightbend)) {
            throw new IllegalStateException(fixture + ": MODEL_CATEGORIES gives " + lightbend
                + ", which is Lightbend's own category; remove the entry");
        }
        if (model == null && lightbend == null) {
            throw new IllegalStateException(fixture + ": Lightbend's " + e.getClass().getName()
                + " has no error category; give the reference model's in ErrorCategory.MODEL_CATEGORIES");
        }
        return "Exception class: " + e.getClass().getName() + "\n"
             + "Category: " + (model != null ? model.category() : lightbend) + "\n"
             + (model != null
                 ? "Category source: o3co reference model; Lightbend's category: "
                   + (lightbend != null ? lightbend : "none") + " (" + model.reason() + ")\n"
                 : "")
             + "Message: " + e.getMessage() + "\n";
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
