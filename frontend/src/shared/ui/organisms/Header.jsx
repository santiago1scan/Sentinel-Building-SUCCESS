import styles from "./Header.module.css";

function Header({ title, subtitle }) {
  return (
    <div className={styles.header}>
      <div className={styles.title}>
        <h1>{title || "Panel principal"}</h1>
        <p>{subtitle || "Monitoreo y coordinación de emergencias"}</p>
      </div>
    </div>
  );
}

export default Header;
