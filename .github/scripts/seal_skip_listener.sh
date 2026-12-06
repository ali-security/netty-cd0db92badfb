#!/bin/bash
# Sealed-build helper: compiles .github/scripts/SkipReasonListener.java into a jar
# registered as a JUnit Platform TestExecutionListener. The build puts it on the
# surefire test classpath via -Dmaven.test.additionalClasspath. It is an explicit
# JPMS module (module-info) as well as a META-INF/services provider, because
# surefire puts it on the module path for testsuite-jpms, whose
# CheckModuleDescriptorTest rejects automatic modules.
set -e
OUT=/tmp/skip-listener
rm -rf "$OUT" && mkdir -p "$OUT/src/seal/skipreport" "$OUT/classes/META-INF/services"
V=1.14.0
./mvnw -B -ntp -q -N org.apache.maven.plugins:maven-dependency-plugin:3.8.1:get -Dartifact=org.junit.platform:junit-platform-launcher:$V
R=$HOME/.m2/repository
newest() { find "$1" -name '*.jar' ! -name '*-sources.jar' ! -name '*-javadoc.jar' 2>/dev/null | sort -V | tail -1; }
MP="$(newest $R/org/junit/platform/junit-platform-launcher/$V):$(newest $R/org/junit/platform/junit-platform-engine/$V)"
MP="$MP:$(newest $R/org/junit/platform/junit-platform-commons/$V):$(newest $R/org/opentest4j/opentest4j)"
MP="$MP:$(newest $R/org/apiguardian/apiguardian-api)"
cp .github/scripts/SkipReasonListener.java "$OUT/src/seal/skipreport/"
cat > "$OUT/src/module-info.java" <<'EOF'
module seal.skipreport {
    requires org.junit.platform.launcher;
    provides org.junit.platform.launcher.TestExecutionListener with seal.skipreport.SkipReasonListener;
}
EOF
javac --release 9 -nowarn --module-path "$MP" -d "$OUT/classes" "$OUT/src/module-info.java" "$OUT/src/seal/skipreport/SkipReasonListener.java"
echo seal.skipreport.SkipReasonListener > "$OUT/classes/META-INF/services/org.junit.platform.launcher.TestExecutionListener"
jar cf "$OUT/skip-listener.jar" -C "$OUT/classes" .
echo "Built $OUT/skip-listener.jar"
