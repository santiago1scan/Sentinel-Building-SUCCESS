import LandingHeader from "../../features/landing/organisms/LandingHeader/LandingHeader";
import LandingHero from "../../features/landing/organisms/LandingHero/LandingHero";
import AboutOverviewSection from "../../features/landing/organisms/AboutOverviewSection/AboutOverviewSection";
import ServicesSection from "../../features/landing/organisms/ServicesSection/ServicesSection";
import EcosystemGallerySection from "../../features/landing/organisms/EcosystemGallerySection/EcosystemGallerySection";
import ProcessCtaSection from "../../features/landing/organisms/ProcessCtaSection/ProcessCtaSection";
import styles from "./HomePage.module.css";

/**
 * Landing page pública de Sentinel Building.
 * Compone únicamente los organismos del feature `landing` (Atomic Design).
 */
function HomePage() {
  return (
    <div className={styles.page}>
      <LandingHeader />
      <LandingHero />
      <main>
        <AboutOverviewSection />
        <ServicesSection />
        <EcosystemGallerySection />
        <ProcessCtaSection />
      </main>
    </div>
  );
}

export default HomePage;
