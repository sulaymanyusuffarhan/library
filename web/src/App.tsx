import React from "react";
import { Route, Routes } from "react-router-dom";
import { Footer, Header } from "./components";
import Home from "./pages/Home";
import Browse from "./pages/Browse";
import SearchPage from "./pages/Search";
import Detail from "./pages/Detail";
import Watch from "./pages/Watch";
import Live from "./pages/Live";
import TvGuide from "./pages/TvGuide";
import Premium from "./pages/Premium";
import Account from "./pages/Account";
import Auth from "./pages/Auth";

export default function App() {
  return (
    <div className="app-shell">
      <Header />
      <main className="main">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/browse/:category" element={<Browse />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/title/:slug" element={<Detail />} />
          <Route path="/watch/:slug" element={<Watch />} />
          <Route path="/live/:kind(tv|radio)?" element={<Live />} />
          <Route path="/tv-guide" element={<TvGuide />} />
          <Route path="/premium" element={<Premium />} />
          <Route path="/account" element={<Account />} />
          <Route path="/login" element={<Auth mode="login" />} />
          <Route path="/register" element={<Auth mode="register" />} />
          <Route path="*" element={<div className="center-msg">404 — Page not found</div>} />
        </Routes>
      </main>
      <Footer />
    </div>
  );
}
