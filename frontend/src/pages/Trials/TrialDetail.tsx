import { useEffect, useRef, useState } from "react";
import { useParams, useNavigate, useLocation, Link } from "react-router-dom";
import { Card } from "../../components/ui/card";
import { Skeleton } from "../../components/ui/skeleton";
import { Button } from "../../components/ui/button";
import { ArrowLeft, Heart, CheckCircle2, ShieldCheck, Activity } from "lucide-react";
import { trialService } from "../../services/trialService";
import { useTrialById } from "../../hooks/useTrialById";
import { useTrials } from "../../hooks/useTrials";
import { useTrialGuides } from "../../hooks/useGuides";
import { countriesOf, trustLabelOf } from "../../utils/trials";
import { EligibilityScreenerModal } from "../../components/trials/EligibilityScreenerModal";
import { ReferPatientModal } from "../../components/trials/ReferPatientModal";
import { DigitalConsentModal } from "../../components/trials/DigitalConsentModal";
import { PatientDisclaimer } from "../../components/trials/PatientDisclaimer";
import { BlockCard } from "../../components/blocks/BlockCard";
import { ReportButton } from "../../components/blocks/ReportButton";
import { TrustBadge } from "../../components/blocks/TrustBadge";
import { ForYouLayer } from "./layers/ForYouLayer";
import { BeforeYouDecideLayer } from "./layers/BeforeYouDecideLayer";
import { PeopleLikeYouLayer } from "./layers/PeopleLikeYouLayer";
import { ResultsLayer } from "./layers/ResultsLayer";
import { BiggerPictureLayer } from "./layers/BiggerPictureLayer";

import { useSaveTrial } from "../../hooks/useSaveTrial";
import { toast } from "sonner";
import { PageHeader } from "../../components/ui/PageHeader";
import { useAuthContext } from "../../contexts/AuthContext";
import { usePageTitle } from "../../utils/pageTitle";

/** Buttons on the coloured header banner. */
const ON_BANNER = "border border-white/40 bg-transparent text-white hover:bg-white/10 hover:text-white";

export default function TrialDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { isAuthenticated, openAuthModal, user, isLoading: authLoading } = useAuthContext();
  const isVerifiedHcp = user?.user_type === "healthcare_professional" && user.is_verified;

  const { data: trial, isLoading, error } = useTrialById(id);
  usePageTitle(trial?.title);
  const { data: sameDisease = [], isLoading: trialsLoading } = useTrials({ disease: trial?.disease_area, limit: 3 }, !!trial);

  const { toggleSave, isSaved: getIsSaved } = useSaveTrial();
  const isSaved = getIsSaved(id ?? "");

  const [isConnected, setIsConnected] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);
  const [consentReferralId, setConsentReferralId] = useState<string | null>(null);

  const handleEnroll = () => {
    if (!isAuthenticated) {
      openAuthModal("Sign in to your Voche account to enroll in clinical trials.");
      return;
    }
    if (!id) return;
    trialService
      .selfEnroll(id)
      .then((referral) => setConsentReferralId(referral.id))
      .catch((err) => toast.error("Could not start enrollment", { description: err.message }));
  };

  const handleConnect = () => {
    if (!isAuthenticated) {
      openAuthModal("Sign in to your Voche account to connect with clinical trials.");
      return;
    }
    if (id) {
      if (isConnected) {
        toast.info("Request Already Pending", {
          description: "You have already requested to connect with this trial.",
        });
        return;
      }
      setIsConnecting(true);
      trialService
        .expressInterest(id)
        .then(() => {
          setIsConnected(true);
          toast.success("Connection Request Sent", {
            description:
              "A trial coordinator will review your profile and contact you shortly.",
          });
        })
        .catch((err) => toast.error("Could not send request", { description: err.message }))
        .finally(() => setIsConnecting(false));
    }
  };

  // /trials/{id}#reviews (from search and reports) lands on that layer once the page is there
  // It waits for the guides above that layer (which differ for a signed-in member), or they would push it down.
  // Once per link: a later reload of the data must not move the reader.
  const { hash } = useLocation();
  const { isLoading: guidesLoading } = useTrialGuides(id ?? "");
  const settled = !!trial && !authLoading && !guidesLoading;
  const scrolledTo = useRef("");
  useEffect(() => {
    if (!settled || !hash || scrolledTo.current === `${id}${hash}`) return;
    scrolledTo.current = `${id}${hash}`;
    document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [settled, id, hash]);

  const rules = trial?.eligibility_rules ?? {};
  const hasRules = Object.values(rules).some((v) => (Array.isArray(v) ? v.length > 0 : v != null && v !== "all"));

  if (isLoading) {
    return (
      <div className="container mx-auto p-4 md:p-8 space-y-6">
        <Skeleton className="h-9 w-32" />
        <Skeleton className="h-40" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          <div className="lg:col-span-2 space-y-6">
            <Skeleton className="h-64" />
            <Skeleton className="h-48" />
            <Skeleton className="h-56" />
          </div>
          <div className="space-y-6">
            <Skeleton className="h-48" />
            <Skeleton className="h-40" />
          </div>
        </div>
      </div>
    );
  }

  if (error || !trial) {
    return (
      <div className="container mx-auto p-4 md:p-8">
        <Button
          variant="ghost"
          onClick={() => navigate("/trials")}
          className="gap-2 pl-0 hover:bg-transparent hover:text-primary-color transition-colors mb-6 cursor-pointer"
        >
          <ArrowLeft size={16} />
          Back to Trials
        </Button>
        <Card className="p-16 text-center border-dashed">
          <Activity className="mx-auto mb-4 text-muted-foreground opacity-50" size={64} />
          <h1 className="text-xl font-semibold mb-2">Trial not found</h1>
          <p className="text-muted-foreground mb-6">
            The trial you're looking for doesn't exist or may have been removed.
          </p>
          <Button className="cursor-pointer" onClick={() => navigate("/trials")}>Browse All Trials</Button>
        </Card>
      </div>
    );
  }

  const trialId = trial.trial_id ?? id!;
  const relatedTrials = sameDisease.filter((t) => t.trial_id !== trial.trial_id).slice(0, 2);
  // Nobody on VOCHE gets the requests of an imported trial, so people go to its own page, with the contacts
  const outsidePage = trial.on_voche === false ? trial.contact_url : undefined;

  const secondaryActions = (
    <>
      {hasRules && (
        <EligibilityScreenerModal trialId={trialId} rules={rules} onConnect={handleConnect} outsidePage={outsidePage}
          onEnroll={!outsidePage && trial.status === "Recruiting" && (!user || user.user_type === "patient") ? handleEnroll : undefined}>
          <Button variant="outline" size="lg" className="border-[hsl(var(--border))]">
            <ShieldCheck aria-hidden="true" /> Check eligibility
          </Button>
        </EligibilityScreenerModal>
      )}
      {!hasRules && (
        <p className="order-last w-full text-sm text-muted-foreground">
          There is no online eligibility check for this trial yet. Read who can join below or ask the trial team.
        </p>
      )}
      {!outsidePage && (
        <Button
          variant="outline"
          size="lg"
          className="border-[hsl(var(--border))]"
          onClick={handleConnect}
          disabled={isConnected || isConnecting}
        >
          {isConnected ? <><CheckCircle2 aria-hidden="true" /> Request pending</> : "Connect with Trial"}
        </Button>
      )}
    </>
  );

  return (
    <div className="container mx-auto p-4 md:p-8 space-y-6 animate-in fade-in duration-500">
      <Button
        variant="ghost"
        onClick={() => navigate("/trials")}
        className="gap-2 pl-0 hover:bg-transparent hover:text-primary-color transition-colors cursor-pointer"
      >
        <ArrowLeft size={16} />
        Back to Trials
      </Button>

      <PageHeader
        title={trial.title}
        description={`Run by ${trial.sponsor || "an unnamed sponsor"}`}
        badgeText={`${trial.disease_area} • ${trial.phase}`}
        action={
          <div className="flex flex-wrap gap-3">
            {isVerifiedHcp && !outsidePage && ["Recruiting", "Not yet recruiting"].includes(trial.status) && (
              <ReferPatientModal trialId={trialId}>
                <Button variant="outline" className={ON_BANNER}>Refer a Patient</Button>
              </ReferPatientModal>
            )}
            <Button
              variant="outline"
              className={ON_BANNER}
              aria-pressed={isSaved}
              onClick={() => toggleSave(id!)}
            >
              <Heart className={isSaved ? "fill-red-500 text-red-500" : ""} aria-hidden="true" />
              {isSaved ? "Saved" : "Save"}
            </Button>
          </div>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <TrustBadge label={trustLabelOf(trial)} />
        <ReportButton type="trial" id={trialId} />
      </div>

      {consentReferralId && (
        <DigitalConsentModal referralId={consentReferralId} open onOpenChange={(o) => !o && setConsentReferralId(null)} />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-10 min-w-0">
          <ForYouLayer trial={trial} actions={secondaryActions} />
          <BeforeYouDecideLayer trialId={trialId} />
          <PeopleLikeYouLayer trialId={trialId} />
          <ResultsLayer trial={trial} />
          <BiggerPictureLayer trialId={trialId} topics={trial.topics} />
        </div>

        <div className="space-y-6">
          <div className="lg:sticky lg:top-24 space-y-6">
            <PatientDisclaimer className="hidden lg:flex rounded-xl p-5 text-sm" />
            <section className="space-y-3" aria-labelledby="related-trials">
              <h2 id="related-trials" className="font-bold text-lg">Related trials</h2>
              {trialsLoading ? (
                <Skeleton className="h-32 w-full" />
              ) : relatedTrials.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No related trials yet.{" "}
                  <Link to="/trials" className="font-semibold text-primary-color hover:underline">
                    Browse all trials
                  </Link>
                </p>
              ) : (
                relatedTrials.map((related) => (
                  <BlockCard
                    key={related.trial_id}
                    kind="trial"
                    title={related.title}
                    href={`/trials/${related.trial_id}`}
                    trustLabel={trustLabelOf(related)}
                    tags={[related.status, countriesOf(related) || related.phase]}
                  />
                ))
              )}
            </section>
          </div>
        </div>
      </div>

      {/* On small screens the disclaimer rides along the bottom; the padding keeps clear of the feedback button */}
      <PatientDisclaimer className="lg:hidden sticky bottom-0 z-40 -mx-10 py-2 ps-4 pe-20 text-xs border-x-0 shadow-lg" />
    </div>
  );
}
