pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
        // Só o NewPipeExtractor (e o nanojson dele) vem do JitPack.
        maven("https://jitpack.io") { content { includeGroupByRegex("com\\.github\\.(TeamNewPipe|teamnewpipe).*") } }
    }
}
rootProject.name = "Maestro"
include(":app")
