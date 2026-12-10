import { FormEvent, useState } from "react";
import Alert from "@cloudscape-design/components/alert";
import Box from "@cloudscape-design/components/box";
import Button from "@cloudscape-design/components/button";
import FormField from "@cloudscape-design/components/form-field";
import Input from "@cloudscape-design/components/input";
import SpaceBetween from "@cloudscape-design/components/space-between";
import Tabs from "@cloudscape-design/components/tabs";

import { ApiError, PlatformCatalog, api } from "../api/client";
import { MiniCloudBrandLogo } from "../components/AwsIcons";

interface AuthPageProps {
  initialMode: "login" | "signup";
  catalog: PlatformCatalog | null;
  onAuthenticated: () => Promise<void>;
  onBackHome: () => void;
}

export function AuthPage({ initialMode, catalog, onAuthenticated, onBackHome }: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "signup">(initialMode);
  const [principalType, setPrincipalType] = useState<"root" | "iam">("root");
  const [accountAlias, setAccountAlias] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const defaults = catalog?.defaults;
  const appName = defaults?.app_name ?? "Mini Cloud";

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "signup") {
        await api.signup(email.trim(), password);
      }
      await api.login(email.trim(), password);
      await onAuthenticated();
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Authentication failed. Please verify the API is reachable.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="aws-auth-shell">
      <header className="aws-auth-header">
        <div className="aws-brand" onClick={onBackHome}>
          <MiniCloudBrandLogo size={30} />
          <div className="aws-brand-mark">
            <span className="aws-brand-text">{appName.toLowerCase()}</span>
            <span className="aws-brand-smile" />
          </div>
        </div>
        <button type="button" className="aws-btn aws-btn-outline-light" onClick={onBackHome}>
          Back to Overview
        </button>
      </header>

      <div className="aws-auth-body">
        <div className="aws-auth-box">
          <SpaceBetween size="l">
            <div>
              <Box variant="h1" fontSize="heading-l" fontWeight="bold">
                {mode === "login" ? `Sign in to ${appName} Console` : `Create ${appName} Account`}
              </Box>
              <Box variant="p" color="text-body-secondary">
                {mode === "login"
                  ? "Access your EC2 compute instances, S3 buckets, and monthly billing."
                  : defaults
                    ? `Provision default IAM quotas (${defaults.default_max_instances} instances, ${defaults.default_max_storage_mb} MB S3 storage).`
                    : "Provision default IAM compute and storage quotas."}
              </Box>
            </div>

            <Tabs
              activeTabId={mode}
              onChange={({ detail }) => {
                setMode(detail.activeTabId as "login" | "signup");
                setError(null);
              }}
              tabs={[
                { id: "login", label: "Sign In (IAM / Root)" },
                { id: "signup", label: "Create Account" },
              ]}
            />

            {error && <Alert type="error">{error}</Alert>}

            <form onSubmit={handleSubmit}>
              <SpaceBetween size="m">
                {mode === "login" && (
                  <div className="aws-role-cards" role="radiogroup" aria-label="Sign in principal type">
                    <button
                      type="button"
                      className={`aws-role-card ${principalType === "root" ? "active" : ""}`}
                      onClick={() => setPrincipalType("root")}
                    >
                      <div style={{ fontWeight: 700, fontSize: "0.92rem", color: "#0f141a" }}>
                        Root user
                      </div>
                      <div style={{ fontSize: "0.78rem", color: "#545b64", marginTop: 3 }}>
                        Account owner with unrestricted control plane access.
                      </div>
                    </button>
                    <button
                      type="button"
                      className={`aws-role-card ${principalType === "iam" ? "active" : ""}`}
                      onClick={() => setPrincipalType("iam")}
                    >
                      <div style={{ fontWeight: 700, fontSize: "0.92rem", color: "#0f141a" }}>
                        IAM user
                      </div>
                      <div style={{ fontSize: "0.78rem", color: "#545b64", marginTop: 3 }}>
                        User within an account performing scoped daily tasks.
                      </div>
                    </button>
                  </div>
                )}

                {mode === "login" && principalType === "iam" && (
                  <FormField
                    label="Account ID (12 digits) or account alias"
                    description="Optional tenant identifier for IAM console sign-in"
                  >
                    <Input
                      value={accountAlias}
                      onChange={({ detail }) => setAccountAlias(detail.value)}
                      placeholder="1234-5678-9012"
                    />
                  </FormField>
                )}

                <FormField
                  label={principalType === "root" ? "Root user email address" : "IAM user email address"}
                  description="Normalized to lowercase IAM identity"
                >
                  <Input
                    type="email"
                    value={email}
                    onChange={({ detail }) => setEmail(detail.value)}
                    placeholder="you@example.com"
                    autoComplete="email"
                  />
                </FormField>

                <FormField
                  label="Password"
                  description={mode === "signup" ? "Minimum 8 characters (Argon2id hashed)" : undefined}
                >
                  <Input
                    type="password"
                    value={password}
                    onChange={({ detail }) => setPassword(detail.value)}
                    placeholder="••••••••"
                    autoComplete={mode === "login" ? "current-password" : "new-password"}
                  />
                </FormField>

                <Button variant="primary" fullWidth loading={submitting} formAction="submit">
                  {mode === "login" ? "Sign In" : "Create Account & Sign In"}
                </Button>
              </SpaceBetween>
            </form>
          </SpaceBetween>
        </div>

        <aside className="aws-auth-promo">
          <SpaceBetween size="m">
            <Box variant="h2" fontSize="heading-m">
              Zero-Trust Multi-Tenant Sandbox
            </Box>
            <Box variant="p" color="text-body-secondary">
              Your {appName} session uses stateless JWT access tokens (
              {defaults ? `${defaults.access_token_expire_minutes}-minute` : "short-lived"} expiry)
              paired with refresh tokens, Redis rate limiting, and dedicated tenant isolation:
            </Box>
            <ul style={{ margin: 0, paddingLeft: "1.2rem", color: "#414d5c", lineHeight: 1.7 }}>
              <li>
                Isolated Docker bridge network (
                <code>{defaults?.docker_network_prefix ?? "minicloud-net"}-&lt;uid&gt;</code>)
              </li>
              <li>
                Private MinIO S3 bucket (
                <code>{defaults?.minio_bucket_prefix ?? "minicloud"}-&lt;uid&gt;</code>)
              </li>
              <li>Async Celery provisioning queue (<code>202 Accepted</code>)</li>
              <li>
                Real-time runtime metering &amp; CSV billing export ({defaults?.currency ?? "USD"})
              </li>
            </ul>
          </SpaceBetween>
        </aside>
      </div>
    </div>
  );
}
