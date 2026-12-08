
import { useState } from "react";
import { useNavigate } from "react-router";
import { authService } from "../../../features/login/services/authService";
import PanelNavbar from "../organisms/PanelNavbar";
import Header from "../organisms/Header";
import styles from "./MainLayout.module.css";

function MainLayout({ children, title, subtitle }) {
  const [signingOut, setSigningOut] = useState(false);
  const navigate = useNavigate();

  async function handleLogout() {
    if (signingOut) return;
    setSigningOut(true);
    try {
      await authService.signOut?.();
    } finally {
      setSigningOut(false);
      navigate("/login", { replace: true });
    }
  }

  return (
    <div className={styles.appContainer}>
      <PanelNavbar onLogout={handleLogout} signingOut={signingOut} />

      <main className={styles.mainContent}>
        {title && <Header title={title} subtitle={subtitle} />}

        <div className={styles.pageContent}>
          {children}
        </div>
      </main>
    </div>
  );
}

export default MainLayout;
