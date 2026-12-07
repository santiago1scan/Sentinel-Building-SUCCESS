import { useEffect, useRef, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { MdShield } from "react-icons/md";
import heroBuilding from "../../assets/sentinel-hero.jpg";
import EyebrowLabel from "../../shared/ui/atoms/badges/EyebrowLabel";
import PublicHeader from "../../shared/ui/organisms/PublicHeader";
import { authService } from "../../features/login/services/authService";
import styles from "./LoginPage.module.css";

function errorMessage(error) {
  if (error?.code === "auth/popup-closed-by-user") {
    return "Cerraste la ventana de Google antes de terminar.";
  }
  if (error?.code === "auth/network-request-failed") {
    return "Sin conexión. Revisa tu red e intenta de nuevo.";
  }
  if (error?.message?.startsWith("Tu cuenta")) {
    return error.message;
  }
  return "No pudimos iniciar sesión. Intenta de nuevo.";
}

function GoogleIcon() {
  return (
    <svg
      className={styles.googleSvg}
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
    >
      <path
        fill="#EA4335"
        d="M12 10.2v3.9h5.4c-.2 1.3-1.5 3.8-5.4 3.8-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.7 3.3 14.6 2.4 12 2.4 6.7 2.4 2.4 6.7 2.4 12s4.3 9.6 9.6 9.6c5.5 0 9.2-3.9 9.2-9.4 0-.6-.1-1.1-.2-1.6H12z"
      />
      <path
        fill="#4285F4"
        d="M21.2 12.2c0-.6-.1-1.1-.2-1.6H12v3.9h5.4c-.3 1.3-1.1 2.4-2.3 3.1l3.5 2.7c2-1.9 2.6-4.7 2.6-8.1z"
      />
      <path
        fill="#FBBC05"
        d="M6 12c0-.7.1-1.4.4-2L2.8 7.2C2 8.7 1.6 10.3 1.6 12s.4 3.3 1.2 4.8L6.4 14c-.3-.6-.4-1.3-.4-2z"
      />
      <path
        fill="#34A853"
        d="M12 21.6c2.6 0 4.8-.9 6.5-2.3l-3.5-2.7c-.9.6-2.1 1-3 1-2.6 0-4.8-1.7-5.6-4.1L2.8 16.8c1.6 3 4.8 4.8 9.2 4.8z"
      />
    </svg>
  );
}

/**
 * Pantalla de acceso para administradores con estética Midnight / Cobalto / Acid Lime.
 * Si la sesión ya está autenticada, redirige automáticamente al panel sin pedir login de nuevo.
 */
function LoginPage() {
  const hasSessionObserver = typeof authService.onSessionChange === "function";
  const [sessionStatus, setSessionStatus] = useState(hasSessionObserver ? "checking" : "signed-out");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const isSigningInRef = useRef(false);
  const navigate = useNavigate();
  const location = useLocation();
  const destination = location.state?.from ?? "/panel";

  useEffect(() => {
    if (!hasSessionObserver) return undefined;
    return authService.onSessionChange((user) => {
      if (isSigningInRef.current) return;
      setSessionStatus(user ? "signed-in" : "signed-out");
    });
  }, [hasSessionObserver]);

  async function handleSignIn() {
    isSigningInRef.current = true;
    setIsLoading(true);
    setError("");

    try {
      await authService.signInWithGoogle();
      navigate(destination, { replace: true });
    } catch (err) {
      isSigningInRef.current = false;
      setError(errorMessage(err));
      setIsLoading(false);
    }
  }

  if (sessionStatus === "signed-in") {
    return <Navigate to={destination} replace />;
  }

  return (
    <div className={styles.page}>
      <PublicHeader action={{ to: "/", label: "Volver al inicio" }} />

      <main className={styles.main}>
        {sessionStatus === "checking" ? (
          <p role="status" className={styles.checking}>
            Verificando sesión…
          </p>
        ) : (
          <div className={styles.layout}>
            <aside className={styles.showcase} aria-hidden="true">
              <img src={heroBuilding} alt="" className={styles.showcaseImg} />
              <div className={styles.showcaseScrim} />
              <div className={styles.showcaseContent}>
                <EyebrowLabel>Sentinel Building · SUCCESS</EyebrowLabel>
                <p className={styles.showcaseTitle}>
                  Monitoreo inteligente para{" "}
                  <span className={styles.showcaseAccent}>edificios seguros.</span>
                </p>
                <p className={styles.showcaseCopy}>
                  Gestiona pisos, planos HD, zonas marcadas en grilla, alertas de sensores y
                  continuidad ante fallas desde una sola consola.
                </p>
                <ul className={styles.featurePills}>
                  <li>4 sensores por nodo</li>
                  <li>Respaldo LoRa 46 B</li>
                  <li>Planos HD por zonas</li>
                </ul>
              </div>
            </aside>

            <form
              className={styles.form}
              aria-labelledby="login-title"
              onSubmit={(event) => {
                event.preventDefault();
                handleSignIn();
              }}
            >
              <div className={styles.badgeIcon} aria-hidden="true">
                <MdShield />
              </div>

              <header className={styles.heading}>
                <EyebrowLabel tone="cobalt">Acceso administrativo</EyebrowLabel>
                <h1 id="login-title" className={styles.title}>Iniciar sesión</h1>
                <p className={styles.subtitle}>Accede al panel de Sentinel Building.</p>
              </header>

              {error && (
                <p role="alert" className={styles.error}>
                  {error}
                </p>
              )}

              <button type="submit" className={styles.provider} disabled={isLoading}>
                <GoogleIcon />
                {isLoading ? "Conectando…" : "Continuar con Google"}
              </button>

              <p className={styles.note}>
                Acceso solo para administradores autorizados. Si necesitas una cuenta,
                solicítala a quien administra el sistema.
              </p>
            </form>
          </div>
        )}
      </main>
    </div>
  );
}

export default LoginPage;
