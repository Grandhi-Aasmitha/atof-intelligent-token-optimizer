package dev.atof;

import com.intellij.credentialStore.CredentialAttributes;
import com.intellij.credentialStore.CredentialAttributesKt;
import com.intellij.ide.passwordSafe.PasswordSafe;
import com.intellij.ide.plugins.auth.PluginRepositoryAuthProvider;
import com.intellij.openapi.updateSettings.impl.UpdateSettings;
import com.intellij.openapi.startup.StartupActivity;
import com.intellij.openapi.project.Project;
import com.intellij.openapi.actionSystem.AnAction;
import com.intellij.openapi.actionSystem.AnActionEvent;
import com.intellij.openapi.ui.Messages;
import com.intellij.credentialStore.Credentials;
import org.jetbrains.annotations.NotNull;
import java.util.Map;

/** Supplies a GitLab token only to the ATOF GitLab project release endpoints. */
public final class ReleaseAuthProvider implements PluginRepositoryAuthProvider {
    private static final String HOST = "innersource.soprasteria.com";
    private static final String SERVICE = CredentialAttributesKt.generateServiceName("ATOF GitLab Releases", "project-564909");

    private static CredentialAttributes attributes() { return new CredentialAttributes(SERVICE); }

    private static void addNativeRepositories() {
        var hosts = UpdateSettings.getInstance().getStoredPluginHosts();
        for (String target : new String[]{
                "https://innersource.soprasteria.com/api/v4/projects/564909/releases/permalink/latest/downloads/updatePlugins-252.xml",
                "https://innersource.soprasteria.com/api/v4/projects/564909/releases/permalink/latest/downloads/updatePlugins-263.xml"})
            if (!hosts.contains(target)) hosts.add(target);
    }

    public static final class RegisterNativeRepository implements StartupActivity.DumbAware {
        @Override public void runActivity(@NotNull Project project) { addNativeRepositories(); }
    }

    @Override public boolean canHandle(@NotNull String rawUrl) {
        try {
            var uri = java.net.URI.create(rawUrl);
            return "https".equalsIgnoreCase(uri.getScheme()) && HOST.equalsIgnoreCase(uri.getHost()) &&
                    uri.getPath() != null && uri.getPath().startsWith("/api/v4/projects/564909/");
        } catch (RuntimeException ignored) { return false; }
    }

    @Override public @NotNull Map<String, String> getAuthHeaders(@NotNull String rawUrl) {
        if (!canHandle(rawUrl)) return Map.of();
        var credentials = PasswordSafe.getInstance().get(attributes());
        if (credentials == null || credentials.getPasswordAsString() == null || credentials.getPasswordAsString().isBlank()) return Map.of();
        return Map.of("PRIVATE-TOKEN", credentials.getPasswordAsString());
    }

    /** User-initiated one-time credential setup; the PAT is stored in the IDE Password Safe. */
    public static final class SetCredentialAction extends AnAction {
        @Override public void actionPerformed(@NotNull AnActionEvent event) {
            String token = Messages.showPasswordDialog("GitLab read_api token for ATOF releases", "ATOF Release Updates");
            if (token == null || token.isBlank()) return;
            PasswordSafe.getInstance().set(attributes(), new Credentials("ATOF GitLab", token));
            addNativeRepositories();
            Messages.showInfoMessage("Credential stored in IntelliJ Password Safe.", "ATOF Release Updates");
        }
    }

    public static final class ClearCredentialAction extends AnAction {
        @Override public void actionPerformed(@NotNull AnActionEvent event) {
            PasswordSafe.getInstance().set(attributes(), null);
            Messages.showInfoMessage("GitLab release credential removed from IntelliJ Password Safe.", "ATOF Release Updates");
        }
    }
}
