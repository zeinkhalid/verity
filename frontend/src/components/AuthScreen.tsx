"use client";

import { useEffect, useRef, useState } from "react";
import {
  fetchAuthProviders,
  loginUser,
  loginWithGoogle,
  registerUser,
} from "@/lib/api";
import type { UserPublic } from "@/lib/types";
import { VerityWordmark } from "./VerityWordmark";

interface Props {
  onAuthenticated: (user: UserPublic) => void;
  onViewBenchmarks?: () => void;
  initialMode?: "login" | "register";
  onBackToLanding?: () => void;
}

interface GoogleCredentialResponse {
  credential?: string;
}

interface GoogleAccountsId {
  initialize: (config: {
    client_id: string;
    callback: (resp: GoogleCredentialResponse) => void;
  }) => void;
  renderButton: (
    parent: HTMLElement,
    options: {
      theme?: string;
      size?: string;
      shape?: string;
      text?: string;
      width?: number;
    }
  ) => void;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: GoogleAccountsId;
      };
    };
  }
}

export function AuthScreen({
  onAuthenticated,
  onViewBenchmarks,
  initialMode = "login",
  onBackToLanding,
}: Props) {
  const [authTab, setAuthTab] = useState<"login" | "register">(initialMode);

  useEffect(() => {
    setAuthTab(initialMode);
  }, [initialMode]);
  const [name, setName] = useState<string>("");
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const [googleClientId, setGoogleClientId] = useState<string | null>(null);
  const [showGoogleSetup, setShowGoogleSetup] = useState<boolean>(false);
  const googleBtnRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let mounted = true;
    fetchAuthProviders().then((p) => {
      if (mounted && p.google_enabled && p.google_client_id) {
        setGoogleClientId(p.google_client_id);
      }
    });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!googleClientId || !googleBtnRef.current) return;

    function initGoogleButton() {
      const gis = window.google?.accounts?.id;
      if (!gis || !googleBtnRef.current || !googleClientId) return;
      gis.initialize({
        client_id: googleClientId,
        callback: async (response: GoogleCredentialResponse) => {
          if (!response.credential) {
            setError("Google did not return a valid sign-in credential.");
            return;
          }
          setError(null);
          setSubmitting(true);
          try {
            const res = await loginWithGoogle(response.credential);
            onAuthenticated(res.user);
          } catch (err) {
            setError(
              err instanceof Error ? err.message : "Google Sign-In failed."
            );
          } finally {
            setSubmitting(false);
          }
        },
      });
      googleBtnRef.current.innerHTML = "";
      const availWidth = googleBtnRef.current.parentElement?.clientWidth ?? 320;
      const btnWidth = Math.min(344, Math.max(240, Math.floor(availWidth)));
      gis.renderButton(googleBtnRef.current, {
        theme: "outline",
        size: "large",
        shape: "pill",
        text: "continue_with",
        width: btnWidth,
      });
    }

    if (window.google?.accounts?.id) {
      initGoogleButton();
      return;
    }

    const scriptId = "verity-google-gsi";
    let script = document.getElementById(scriptId) as HTMLScriptElement | null;
    if (!script) {
      script = document.createElement("script");
      script.id = scriptId;
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }
    script.addEventListener("load", initGoogleButton);
    return () => {
      script?.removeEventListener("load", initGoogleButton);
    };
  }, [googleClientId, onAuthenticated]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res =
        authTab === "register"
          ? await registerUser(name.trim(), email.trim(), password)
          : await loginUser(email.trim(), password);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-[100dvh] flex flex-col items-center justify-center bg-canvas px-4 sm:px-gutter-lg py-8 sm:py-12 relative">
      {onBackToLanding && (
        <button
          type="button"
          onClick={onBackToLanding}
          className="mb-4 sm:mb-5 inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-surface border border-border hover:border-border-strong font-label text-label-md text-ink-secondary hover:text-ink transition-colors"
        >
          ← Back to home
        </button>
      )}
      <div className="w-full max-w-[408px] bg-card rounded-xl border border-border shadow-editorial-md p-5 sm:p-8 space-y-5 sm:space-y-6 animate-fade-up">
        {/* Editorial Brand Header */}
        <div className="flex flex-col items-center text-center space-y-2">
          <VerityWordmark size="lg" />
          <p className="font-body text-body-sm text-ink-secondary">
            Sign in to your private study &amp; writing workspace
          </p>
        </div>

        {/* Continue with Google */}
        <div className="space-y-3">
          {googleClientId ? (
            <div ref={googleBtnRef} className="flex justify-center min-h-[42px]" />
          ) : (
            <div className="space-y-2">
              <button
                type="button"
                onClick={() => setShowGoogleSetup((v) => !v)}
                className="w-full py-2.5 px-gutter-md rounded-full bg-surface border border-border hover:border-border-strong flex items-center justify-center gap-2.5 font-label text-label-md text-ink active:scale-[0.99] transition-all duration-state-change"
              >
                <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                  <path
                    fill="#4285F4"
                    d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.51h6.47a5.53 5.53 0 0 1-2.4 3.63v3h3.88c2.27-2.09 3.54-5.17 3.54-8.87z"
                  />
                  <path
                    fill="#34A853"
                    d="M12 24c3.24 0 5.95-1.07 7.94-2.91l-3.88-3c-1.08.72-2.45 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.95H1.28v3.1A12 12 0 0 0 12 24z"
                  />
                  <path
                    fill="#FBBC05"
                    d="M5.28 14.29A7.2 7.2 0 0 1 4.9 12c0-.79.14-1.56.38-2.29v-3.1H1.28A12 12 0 0 0 0 12c0 1.94.46 3.77 1.28 5.39l4-3.1z"
                  />
                  <path
                    fill="#EA4335"
                    d="M12 4.76c1.76 0 3.34.61 4.58 1.8l3.43-3.43C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.28 6.61l4 3.1C6.23 6.87 8.88 4.76 12 4.76z"
                  />
                </svg>
                <span>Continue with Google</span>
                <span className="rounded-full bg-card border border-border px-2 py-0.5 font-mono text-[10px] text-ink-muted">
                  Setup
                </span>
              </button>

              <div
                className={`grid transition-[grid-template-rows,opacity] duration-300 ease-spring ${
                  showGoogleSetup
                    ? "grid-rows-[1fr] opacity-100"
                    : "grid-rows-[0fr] opacity-0"
                }`}
              >
                <div className="overflow-hidden">
                  <div className="rounded-md bg-sage-soft border border-border p-3 font-body text-[12px] text-ink space-y-1">
                    <p className="font-label text-sage">
                      Enable free Google Sign-In (2 min):
                    </p>
                    <ol className="list-decimal pl-4 space-y-0.5 text-ink-secondary">
                      <li>
                        Create a free Web OAuth Client ID in Google Cloud Console.
                      </li>
                      <li>
                        Add Authorized JavaScript origin:{" "}
                        <code className="font-mono text-ink">http://localhost:3000</code>
                      </li>
                      <li>
                        Paste it into{" "}
                        <code className="font-mono text-ink">
                          VERITY_GOOGLE_CLIENT_ID
                        </code>{" "}
                        in <code className="font-mono">.env</code> and restart backend.
                      </li>
                    </ol>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Divider */}
          <div className="flex items-center gap-3 pt-1">
            <span className="h-px flex-1 bg-border" />
            <span className="font-label text-[11px] uppercase tracking-[0.08em] text-ink-muted">
              or with email
            </span>
            <span className="h-px flex-1 bg-border" />
          </div>
        </div>

        {/* Segmented Control */}
        <div
          role="tablist"
          aria-label="Authentication mode"
          className="relative grid grid-cols-2 p-1 rounded-full bg-surface border border-border"
        >
          <span
            aria-hidden="true"
            className={`pointer-events-none absolute top-1 bottom-1 left-1 w-[calc(50%-4px)] rounded-full bg-card border border-border shadow-editorial transition-transform duration-300 ease-spring ${
              authTab === "register" ? "translate-x-full" : "translate-x-0"
            }`}
          />
          <button
            role="tab"
            type="button"
            aria-selected={authTab === "login"}
            onClick={() => {
              setAuthTab("login");
              setError(null);
            }}
            className={`relative z-10 py-1.5 rounded-full font-label text-label-md transition-colors duration-state-change ${
              authTab === "login"
                ? "text-ink"
                : "text-ink-secondary hover:text-ink"
            }`}
          >
            Sign In
          </button>
          <button
            role="tab"
            type="button"
            aria-selected={authTab === "register"}
            onClick={() => {
              setAuthTab("register");
              setError(null);
            }}
            className={`relative z-10 py-1.5 rounded-full font-label text-label-md transition-colors duration-state-change ${
              authTab === "register"
                ? "text-ink"
                : "text-ink-secondary hover:text-ink"
            }`}
          >
            Create Account
          </button>
        </div>

        {error && (
          <div className="rounded-md bg-status-error-bg border border-status-error/25 px-3.5 py-2.5 font-body text-body-sm text-status-error animate-pop-in">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {authTab === "register" && (
            <div className="space-y-1.5">
              <label
                htmlFor="auth-name"
                className="block font-label text-label-md text-ink-secondary"
              >
                Full Name
              </label>
              <input
                id="auth-name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Alex Rivera"
                className="w-full rounded-md bg-surface border border-border px-3.5 py-2.5 font-body text-[16px] sm:text-body-md text-ink placeholder:text-ink-muted focus:border-sage focus:ring-2 focus:ring-sage/15 focus:outline-none transition-all"
              />
            </div>
          )}

          <div className="space-y-1.5">
            <label
              htmlFor="auth-email"
              className="block font-label text-label-md text-ink-secondary"
            >
              Email
            </label>
            <input
              id="auth-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@university.edu"
              className="w-full rounded-md bg-surface border border-border px-3.5 py-2.5 font-body text-[16px] sm:text-body-md text-ink placeholder:text-ink-muted focus:border-sage focus:ring-2 focus:ring-sage/15 focus:outline-none transition-all"
            />
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="auth-password"
              className="block font-label text-label-md text-ink-secondary"
            >
              Password
            </label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={
                authTab === "register" ? "At least 6 characters" : "Enter your password"
              }
              className="w-full rounded-md bg-surface border border-border px-3.5 py-2.5 font-body text-[16px] sm:text-body-md text-ink placeholder:text-ink-muted focus:border-sage focus:ring-2 focus:ring-sage/15 focus:outline-none transition-all"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2.5 rounded-full bg-cta text-on-cta hover:bg-cta-hover font-label text-label-lg active:scale-[0.99] disabled:opacity-50 transition-all duration-state-change"
          >
            {submitting
              ? authTab === "register"
                ? "Creating account..."
                : "Signing in..."
              : authTab === "register"
              ? "Create Account"
              : "Sign In"}
          </button>
        </form>

        <div className="pt-4 border-t border-border flex items-center justify-between text-[12px] text-ink-muted">
          <span>Stored locally in SQLite</span>
          {onViewBenchmarks && (
            <button
              type="button"
              onClick={onViewBenchmarks}
              className="font-label text-sage hover:underline"
            >
              Benchmarks
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
