import { ButtonLink, Container } from "@/components/ui";

export default function NotFound() {
  return (
    <Container className="py-24 text-center">
      <p className="text-sm font-semibold text-brand-600">404</p>
      <h1 className="mt-2 text-3xl font-bold tracking-tight text-ink">This page does not exist</h1>
      <p className="mt-3 text-slate-600">It may have moved when the site was reorganised.</p>
      <div className="mt-6 flex justify-center gap-3">
        <ButtonLink href="/">Home</ButtonLink>
        <ButtonLink href="/results/" variant="secondary">
          Results
        </ButtonLink>
      </div>
    </Container>
  );
}
