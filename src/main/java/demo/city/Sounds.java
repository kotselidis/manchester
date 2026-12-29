package demo.city;

import io.quarkus.vertx.http.runtime.filters.Filters;
import jakarta.enterprise.event.Observes;
import jakarta.inject.Singleton;

/** The files of the narrator and the music are MP3. They have another ending, because JBang cannot fetch files that end in mp3 from a private repository. */
@Singleton
class Sounds {

    void tellTheBrowser(@Observes Filters filters) {
        filters.register(call -> {
            if (call.normalizedPath().endsWith(".sound")) {
                call.response().putHeader("Content-Type", "audio/mpeg");
            }
            call.next();
        }, 100);
    }
}
