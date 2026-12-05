import { useEffect, useRef } from "react";
import { Ellipsis, LogOut, X, type LucideIcon } from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";

type Destination = { to: string; label: string; icon: LucideIcon; tab?: string; count?: number };

export default function MobileNavigation({ links, userName, logout, pending, failed }: {
  links: Destination[]; userName: string; logout: () => void; pending: boolean; failed: boolean;
}) {
  const more = useRef<HTMLDialogElement>(null);
  const { pathname } = useLocation();
  useEffect(() => { more.current?.close(); }, [pathname]);
  useEffect(() => {
    const desktop = matchMedia("(min-width: 780px)");
    const close = () => { if (desktop.matches) more.current?.close(); };
    desktop.addEventListener("change", close);
    return () => desktop.removeEventListener("change", close);
  }, []);
  return <div className="mobile-navigation">
    <nav className="mobile-tabs" aria-label="Navegação principal">
      {links.filter(({ tab }) => tab).map(({ to, tab, icon: Icon }) => <NavLink key={to} to={to}>
        <Icon size={20} aria-hidden="true" /><span>{tab}</span>
      </NavLink>)}
      <button type="button" aria-haspopup="dialog" aria-controls="mobile-more" onClick={() => more.current?.showModal()}>
        <Ellipsis size={20} aria-hidden="true" /><span>Mais</span>
      </button>
    </nav>
    <dialog ref={more} id="mobile-more" className="extension-dialog" aria-labelledby="mobile-more-title">
      <div className="extension-dialog-header"><h2 id="mobile-more-title">Mais opções</h2>
        <button className="icon-btn" type="button" aria-label="Fechar menu" onClick={() => more.current?.close()}><X size={20} /></button>
      </div>
      <div className="extension-dialog-body">
        <nav className="mobile-more-links" aria-label="Outros destinos">
          {links.filter(({ tab }) => !tab).map(({ to, label, icon: Icon, count }) => <NavLink key={to} to={to} onClick={() => more.current?.close()}>
            <Icon size={20} aria-hidden="true" /><span>{label}{count ? ` · ${count} abertas` : ""}</span>
          </NavLink>)}
        </nav>
        <div className="mobile-user"><strong>{userName}</strong>
          <button className="btn btn-outline" type="button" onClick={logout} disabled={pending}><LogOut size={16} aria-hidden="true" /> Sair</button>
        </div>
        {failed && <p className="alert error" role="alert">Não foi possível sair. Tente novamente.</p>}
      </div>
    </dialog>
  </div>;
}
