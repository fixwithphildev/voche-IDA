import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useSavedTrials } from "../../hooks/useSavedTrials";
import { Skeleton } from "../../components/ui/skeleton";

import { PageHeader } from "../../components/ui/PageHeader";
import { Card } from "../../components/ui/card";
import { CardLink } from "../../components/ui/CardLink";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Badge } from "../../components/ui/badge";
import { Label } from "../../components/ui/label";
import { Switch } from "../../components/ui/switch";
import { TrialAlertModal } from "../../components/trials/TrialAlertModal";
import { useAuthContext } from "../../contexts/AuthContext";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";

import { useTrialOverview, useTrialPage } from "../../hooks/useTrials";
import { countriesOf } from "../../utils/trials";
import { useSaveTrial } from "../../hooks/useSaveTrial";

import {
  Search,
  Filter,
  MapPin,
  Calendar,
  Building,
  FileText,
  ChevronRight,
  Heart,
  FlaskConical,
  Clock,
  BellPlus,
} from "lucide-react";

const PHASE_OPTIONS = [
  "all", "Phase 1", "Phase 2", "Phase 3", "Phase 4", "Post-Market",
];

const STATUS_OPTIONS = [
  "all", "Not yet recruiting", "Recruiting", "Active", "Completed", "Suspended", "Terminated"
];

export default function Trials() {
  const navigate = useNavigate();
  const { toggleSave, isSaved } = useSaveTrial();
  const { isAuthenticated, openAuthModal } = useAuthContext();
  const [eligibleForMe, setEligibleForMe] = useState(false);
  const { savedTrialIds: savedTrials } = useSavedTrials();

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedDisease, setSelectedDisease] = useState("all");
  const [selectedPhase, setSelectedPhase] = useState("all");
  const [selectedStatus, setSelectedStatus] = useState("all");
  const [locationQuery, setLocationQuery] = useState("");
  const [sponsorQuery, setSponsorQuery] = useState("");
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const itemsPerPage = 10;

  const [debouncedSearchQuery, setDebouncedSearchQuery] = useState("");
  const [debouncedLocationQuery, setDebouncedLocationQuery] = useState("");
  const [debouncedSponsorQuery, setDebouncedSponsorQuery] = useState("");

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearchQuery(searchQuery);
    }, 500);
    return () => clearTimeout(handler);
  }, [searchQuery]);

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedLocationQuery(locationQuery);
    }, 500);
    return () => clearTimeout(handler);
  }, [locationQuery]);

  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSponsorQuery(sponsorQuery);
    }, 500);
    return () => clearTimeout(handler);
  }, [sponsorQuery]);

  const { data: overview } = useTrialOverview();
  const { data: found, isLoading, error } = useTrialPage({
    search: debouncedSearchQuery,
    disease: selectedDisease,
    phase: selectedPhase,
    status: selectedStatus,
    location: debouncedLocationQuery,
    sponsor: debouncedSponsorQuery,
    eligibleForMe: isAuthenticated && eligibleForMe,
    page: currentPage,
    limit: itemsPerPage,
  });
  const trials = found?.items ?? [];
  const total = found?.total ?? 0;
  const totalPages = found?.pages ?? 0;

  const handlePageChange = (page: number) => {
    if (page > 0 && page <= totalPages) {
      setCurrentPage(page);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  return (
    <div className="container mx-auto p-6 space-y-8 animate-in fade-in slide-in-from-bottom-3 duration-500">
      <PageHeader
        title="Clinical Trial Navigator"
        description="Discover clinical trials that match your profile."
        badgeText={overview && `${overview.trials} ${overview.trials === 1 ? 'trial' : 'trials'}`}
        action={
          <div className="hidden md:block">
            <div className="w-20 h-20 bg-white/20 rounded-full flex items-center justify-center backdrop-blur-md shadow-lg">
              <FlaskConical size={32} className="text-white" />
            </div>
          </div>
        }
      />

      {/* Search + Filters */}
      <Card className="p-6 border-0 shadow-sm bg-background/60 backdrop-blur-sm">
        <div className="space-y-5">
          <div className="relative">
            <Search className="absolute left-4 top-3.5 h-4 w-4 text-muted-foreground" />
            <Input
              aria-label="Search trials"
              placeholder="Search by disease, title or place, for example: malaria Kenya"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setCurrentPage(1);
              }}
              className="pl-10 h-12"
            />
          </div>

          <div className="grid md:grid-cols-3 gap-4">
            <Select
              value={selectedDisease}
              onValueChange={(v) => {
                setSelectedDisease(v);
                setCurrentPage(1);
              }}
            >
              <SelectTrigger aria-label="Disease area">
                <SelectValue placeholder="Disease Area" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Diseases</SelectItem>
                {overview?.areas.map(({ name, trials: count }) => (
                  <SelectItem key={name} value={name}>{name} ({count})</SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select
              value={selectedPhase}
              onValueChange={(v) => {
                setSelectedPhase(v);
                setCurrentPage(1);
              }}
            >
              <SelectTrigger aria-label="Trial phase">
                <SelectValue placeholder="Trial Phase" />
              </SelectTrigger>
              <SelectContent>
                {PHASE_OPTIONS.map((phase) => (
                  <SelectItem key={phase} value={phase}>
                    {phase === "all" ? "All Phases" : phase}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Button 
              variant="outline" 
              className={`flex gap-2 cursor-pointer ${showMoreFilters ? 'bg-primary/10 text-primary font-bold' : ''}`}
              onClick={() => setShowMoreFilters(!showMoreFilters)}
              aria-expanded={showMoreFilters}
            >
              <Filter size={16} />
              {showMoreFilters ? "Less Filters" : "More Filters"}
            </Button>
          </div>

          {showMoreFilters && (
            <div className="grid md:grid-cols-3 gap-4 pt-2 animate-in fade-in duration-300 slide-in-from-top-2">
              <Select
                value={selectedStatus}
                onValueChange={(v) => {
                  setSelectedStatus(v);
                  setCurrentPage(1);
                }}
              >
                <SelectTrigger aria-label="Trial status">
                  <SelectValue placeholder="Trial Status" />
                </SelectTrigger>
                <SelectContent>
                  {STATUS_OPTIONS.map((status) => (
                    <SelectItem key={status} value={status}>
                      {status === "all" ? "All Statuses" : status}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <div className="relative">
                <MapPin className="absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" />
                <Input
                  aria-label="Location"
                  placeholder="Location (e.g. USA, France)"
                  value={locationQuery}
                  onChange={(e) => {
                    setLocationQuery(e.target.value);
                    setCurrentPage(1);
                  }}
                  className="pl-9 h-11 bg-muted border-0"
                />
              </div>

              <div className="relative">
                <Building className="absolute left-3 top-3.5 h-4 w-4 text-muted-foreground" />
                <Input
                  aria-label="Sponsor"
                  placeholder="Sponsor (e.g. BioMed, WHO)"
                  value={sponsorQuery}
                  onChange={(e) => {
                    setSponsorQuery(e.target.value);
                    setCurrentPage(1);
                  }}
                  className="pl-9 h-11 bg-muted border-0"
                />
              </div>
            </div>
          )}

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pt-1">
            {isAuthenticated ? (
              <div className="flex items-center gap-3">
                <Switch
                  id="eligible-for-me"
                  checked={eligibleForMe}
                  onCheckedChange={(checked) => {
                    setEligibleForMe(checked);
                    setCurrentPage(1);
                  }}
                />
                <Label htmlFor="eligible-for-me" className="text-sm cursor-pointer">
                  Only trials matching my profile
                </Label>
              </div>
            ) : (
              <div />
            )}
            {isAuthenticated ? (
              <TrialAlertModal>
                <Button variant="outline" className="h-11 gap-2 cursor-pointer">
                  <BellPlus size={16} />
                  Create Trial Alert
                </Button>
              </TrialAlertModal>
            ) : (
              <Button
                variant="outline"
                className="h-11 gap-2 cursor-pointer"
                onClick={() => openAuthModal("Sign in to your Voche account to create trial alerts.")}
              >
                <BellPlus size={16} />
                Create Trial Alert
              </Button>
            )}
          </div>
        </div>
      </Card>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: "Trials Found", value: total, color: "text-foreground" },
          { label: "Disease Areas", value: overview?.areas.length ?? 0, color: "text-teal-color" },
          { label: "Countries", value: overview?.countries ?? 0, color: "text-purple-color" },
          { label: "Saved Trials", value: savedTrials.length, color: "text-coral-text" },
        ].map((stat, i) => (
          <Card key={i} className="p-5 text-center rounded-xl border-0">
            <div className={`text-3xl font-bold ${stat.color} mb-1`}>{stat.value}</div>
            <div className="text-xs uppercase text-muted-foreground tracking-wide mt-1">{stat.label}</div>
          </Card>
        ))}
      </div>

      <p role="status" className="sr-only">{isLoading || error ? "" : `${total} ${total === 1 ? 'trial' : 'trials'} found`}</p>

      {/* Loading state */}
      {isLoading ? (
        <div className="space-y-4">
          {[...Array(3)].map((_, i) => (
            <Card key={i} className="p-6 border-0">
              <div className="space-y-4">
                <div className="flex gap-2">
                  <Skeleton className="h-5 w-20 rounded-full" />
                  <Skeleton className="h-5 w-16 rounded-full" />
                  <Skeleton className="h-5 w-24 rounded-full" />
                </div>
                <Skeleton className="h-6 w-3/4" />
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-2/3" />
                <div className="grid md:grid-cols-2 gap-4 pt-2">
                  <div className="space-y-3">
                    <Skeleton className="h-10 rounded-lg" />
                    <Skeleton className="h-10 rounded-lg" />
                  </div>
                  <div className="space-y-3">
                    <Skeleton className="h-10 rounded-lg" />
                    <Skeleton className="h-10 rounded-lg" />
                  </div>
                </div>
              </div>
            </Card>
          ))}
        </div>
      ) : error ? (
        <Card className="p-16 text-center border-0">
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <FileText size={30} className="text-red-400" />
          </div>
          <h2 className="text-xl font-semibold mb-2">Failed to load trials</h2>
          <p className="text-muted-foreground text-sm">
            {/* e.g. "Add your condition or country to your profile to use this filter" */}
            {eligibleForMe && (error as { message?: string }).message
              ? (error as { message?: string }).message
              : "Something went wrong. Please try again."}
          </p>
          {eligibleForMe ? (
            <Button variant="outline" className="mt-6 border-0 cursor-pointer" onClick={() => setEligibleForMe(false)}>
              Show all trials
            </Button>
          ) : (
            <Button variant="outline" className="mt-6 border-0 cursor-pointer" onClick={() => window.location.reload()}>
              Retry
            </Button>
          )}
        </Card>
      ) : (
        <div className="space-y-4">
          {trials.map((trial) => (
            <Card
              key={trial.trial_id} 
              className="group p-6 hover:shadow-xl transition-all duration-300 cursor-pointer border-transparent hover:border-primary/20"
              onClick={() => navigate(`/trials/${trial.trial_id}`)} 
            >
              <div className="flex flex-col lg:flex-row lg:items-start gap-6">
                <div className="flex-1 space-y-4">
                  <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-3">
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="default" className="bg-primary/90 hover:bg-primary">
                        {trial.disease_area} 
                      </Badge>
                      <Badge variant="outline" className="border-primary/20 text-primary">
                        {trial.phase}
                      </Badge>
                      <Badge variant="secondary" className="bg-secondary text-secondary-foreground">
                        {trial.status} {/* ← was Enrolling: enrollment/maxEnrollment */}
                      </Badge>
                    </div>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={(e) => { e.stopPropagation(); toggleSave(trial.trial_id); }} 
                      aria-label="Save this trial"
                      aria-pressed={isSaved(trial.trial_id)}
                      className="rounded-full hover:bg-muted cursor-pointer"
                    >
                      <Heart
                        size={20}
                        className={`transition-colors duration-300 ${
                          isSaved(trial.trial_id) 
                            ? "fill-red-500 text-red-500"
                            : "text-muted-foreground group-hover:text-red-500"
                        }`}
                      />
                    </Button>
                  </div>

                  <div>
                    <h2 className="text-xl font-bold mb-2 break-words group-hover:text-primary transition-colors">
                      <CardLink to={`/trials/${trial.trial_id}`}>{trial.title}</CardLink>
                    </h2>
                    <p className="text-muted-foreground leading-relaxed line-clamp-3">
                      {trial.summary || "No description available."} 
                    </p>
                  </div>

                  <div className="grid md:grid-cols-2 gap-4 pt-2">
                    <div className="space-y-3">
                      <div className="flex items-center gap-3 text-sm p-2 rounded-lg bg-muted/30">
                        <Building size={16} className="text-primary-color" />
                        <div>
                          <span className="text-xs font-semibold text-muted-foreground uppercase block">Sponsor</span>
                          <span className="font-medium">{trial.sponsor || "N/A"}</span>
                        </div>
                      </div>
                      <div className="flex items-center gap-3 text-sm p-2 rounded-lg bg-muted/30">
                        <MapPin size={16} className="text-primary-color" />
                        <div>
                          <span className="text-xs font-semibold text-muted-foreground uppercase block">Location</span>
                          <span className="font-medium">
                            {countriesOf(trial) || "Not specified"}
                          </span>
                        </div>
                      </div>
                    </div>
                    <div className="space-y-3">
                      <div className="flex items-center gap-3 text-sm p-2 rounded-lg bg-muted/30">
                        <Calendar size={16} className="text-primary-color" />
                        <div>
                          <span className="text-xs font-semibold text-muted-foreground uppercase block">Started</span>
                          <span className="font-medium">
                            {trial.start_date 
                              ? new Date(trial.start_date).toLocaleDateString()
                              : "TBD"}
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center gap-3 text-sm p-2 rounded-lg bg-muted/30">
                        <Clock size={16} className="text-primary-color" />
                        <div>
                          <span className="text-xs font-semibold text-muted-foreground uppercase block">Est. Completion</span>
                          <span className="font-medium">
                            {trial.estimated_completion 
                              ? new Date(trial.estimated_completion).toLocaleDateString()
                              : "TBD"}
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Eligibility criteria */}
                  {trial.eligibility_criteria && ( 
                    <div className="bg-muted/10 rounded-xl p-4 border border-dashed border-border">
                      <h3 className="font-semibold text-sm mb-3 flex items-center gap-2">
                        <FileText size={14} /> Key Eligibility
                      </h3>
                      <p className="text-sm text-muted-foreground line-clamp-3">
                        {trial.eligibility_criteria}
                      </p>
                    </div>
                  )}
                </div>

                <div className="lg:w-56 space-y-3 lg:border-l lg:pl-6 lg:border-border/50">
                  <Button
                    className="w-full gap-2 shadow-md cursor-pointer"
                    onClick={(e) => {
                      e.stopPropagation();
                      navigate(`/trials/${trial.trial_id}`);
                    }}
                  >
                    View Details
                    <ChevronRight size={16} />
                  </Button>
                  <Button
                    variant="outline"
                    className="w-full gap-2 border-primary/20 text-primary hover:bg-primary/60 cursor-pointer"
                    onClick={(e) => {
                      e.stopPropagation();
                      navigate(`/trials/${trial.trial_id}`);
                    }}
                  >
                    <FileText size={16} />
                    Eligibility Quiz
                  </Button>
                  {/* An imported trial has a goal, but the register doesn't say how many people joined */}
                  {trial.sync_source !== "manual" ? (!!trial.max_enrollment && (
                    <p className="pt-2 text-xs text-muted-foreground">
                      Looking for <span className="font-bold text-primary">{trial.max_enrollment.toLocaleString("en")}</span> people in total
                    </p>
                  )) : (() => {
                    const currentEnrollment = trial.enrollment_count ?? trial.enrollment ?? 0;
                    return (
                      <div className="pt-2">
                        <div className="flex justify-between text-xs mb-1 font-medium">
                          <span className="text-[10px] uppercase font-bold text-muted-foreground">Enrollment</span>
                          <span className="text-xs font-bold text-primary">
                            {currentEnrollment} / {trial.max_enrollment || "?"}
                          </span>
                        </div>
                        <div className="h-2 bg-muted rounded-full overflow-hidden w-full">
                          <div
                            className="h-full bg-primary rounded-full transition-all duration-1000 ease-out"
                            style={{
                              width: trial.max_enrollment
                                ? `${Math.min((currentEnrollment / trial.max_enrollment) * 100, 100)}%`
                                : "0%",
                            }}
                          />
                        </div>
                      </div>
                    );
                  })()}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Pagination */}
      {!isLoading && !error && totalPages > 1 && (
        <div className="flex justify-center items-center gap-4 py-8">
          <Button
            variant="outline"
            className="border-0 cursor-pointer"
            disabled={currentPage === 1}
            onClick={() => handlePageChange(currentPage - 1)}
          >
            Previous
          </Button>
          <span className="text-sm font-medium">
            Page {currentPage} of {totalPages}
          </span>
          <Button
            variant="outline"
            className="border-0 cursor-pointer"
            disabled={currentPage === totalPages}
            onClick={() => handlePageChange(currentPage + 1)}
          >
            Next
          </Button>
        </div>
      )}

      {/* Empty state */}
      {!isLoading && !error && trials.length === 0 && (
        <Card className="p-16 text-center border-0">
          <div className="w-16 h-16 bg-muted rounded-full flex items-center justify-center mx-auto mb-4">
            <FileText size={30} className="opacity-50" />
          </div>
          <h2 className="text-xl font-semibold mb-2">No trials found</h2>
          <p className="text-muted-foreground text-sm">Try adjusting your search or filters.</p>
          <Button
            variant="outline"
            className="mt-6 border-0 cursor-pointer"
            onClick={() => {
              setSearchQuery("");
              setSelectedDisease("all");
              setSelectedPhase("all");
              setSelectedStatus("all");
              setLocationQuery("");
              setSponsorQuery("");
            }}
          >
            Clear Filters
          </Button>
        </Card>
      )}
    </div>
  );
}