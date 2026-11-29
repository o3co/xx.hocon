import com.typesafe.config.*;
import java.io.File;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

/**
 * Lightbend 1.4.10 outcomes for the sibling gate's documents (generate/reference-model/sibling_lbstatus.py).
 *
 * Reads the .conf paths listed in -Dsibling.list, resolves each with ConfigResolveOptions.noSystem()
 * (allowUnresolved when -Dsibling.au=1), and writes "path<TAB>result" lines to -Dsibling.out:
 * the concise JSON render (strict), "R <render>" / "U <render>" (allowUnresolved: resolved or not), or
 * "ERR <exception class>[ cycle]" for a ConfigException, "CRASH <class>" for anything else (a stack overflow);
 * a run longer than 10 s is "TIMEOUT". Not part of `make generate`.
 */
public class SiblingLightbend {
    public static void main(String[] a) throws Exception {
        boolean au = "1".equals(System.getProperty("sibling.au"));
        List<String> files = Files.readAllLines(Paths.get(System.getProperty("sibling.list")));
        StringBuilder out = new StringBuilder();
        ExecutorService ex = Executors.newSingleThreadExecutor();
        for (String f : files) {
            if (f.isBlank()) continue;
            Future<String> fu = ex.submit(() -> run(f, au));
            String r;
            try { r = fu.get(10, TimeUnit.SECONDS); }
            catch (TimeoutException t) { fu.cancel(true); ex.shutdownNow(); ex = Executors.newSingleThreadExecutor(); r = "TIMEOUT"; }
            catch (ExecutionException e) { r = "CRASH " + e.getCause().getClass().getSimpleName(); }
            out.append(f).append('\t').append(r.replace('\n', ' ')).append('\n');
        }
        ex.shutdownNow();
        Files.writeString(Paths.get(System.getProperty("sibling.out")), out.toString());
        System.exit(0);
    }

    static String run(String f, boolean au) {
        try {
            Config c = ConfigFactory.parseFile(new File(f), ConfigParseOptions.defaults().setAllowMissing(false));
            ConfigResolveOptions o = ConfigResolveOptions.noSystem();
            if (au) o = o.setAllowUnresolved(true);
            Config r = c.resolve(o);
            if (au) return (r.isResolved() ? "R " : "U ") + r.root().render(ConfigRenderOptions.concise());
            return r.root().render(ConfigRenderOptions.concise());
        } catch (ConfigException e) {
            String n = e.getClass().getName(); n = n.substring(n.lastIndexOf('.') + 1);
            String m = e.getMessage();
            return "ERR " + n + (m != null && m.contains("part of a cycle") ? " cycle" : "");
        } catch (Throwable e) { return "CRASH " + e.getClass().getSimpleName(); }
    }
}
