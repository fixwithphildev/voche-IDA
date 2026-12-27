import { useState } from 'react';
import { Badge, badgeVariants } from '../ui/badge';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { X, Plus } from 'lucide-react';

interface InterestSelectorProps {
    selectedInterests: string[];
    onChange: (interests: string[]) => void;
    isEditing: boolean;
}

const predefinedInterests = [
    'HIV/AIDS',
    'Tuberculosis',
    'Malaria',
    'Vaccines',
    'Antimicrobial Resistance',
    'Cancer',
    'Diabetes',
    'Cardiovascular',
    'Mental Health',
    'Nutrition',
    'Neurology',
    'Dermatology',
    'Pediatrics',
    'Infectious Diseases',
    'Rare Diseases',
    'Geriatrics',
    'Autoimmune Diseases',
    'Gastroenterology',
    'Respiratory Health',
    'Ophthalmology',
    'Genomics'
];

export function InterestSelector({ selectedInterests, onChange, isEditing }: InterestSelectorProps) {
    const [customInterest, setCustomInterest] = useState('');

    // The button that was used disappears: put the keyboard on the one beside it
    const toggleFrom = (button: HTMLElement, interest: string) => {
        const beside = button.nextElementSibling ?? button.previousElementSibling ?? document.getElementById('custom-interest');
        toggleInterest(interest);
        (beside as HTMLElement | null)?.focus();
    };

    const toggleInterest = (interest: string) => {
        if (!isEditing) return;

        if (selectedInterests.includes(interest)) {
            onChange(selectedInterests.filter(i => i !== interest));
        } else {
            onChange([...selectedInterests, interest]);
        }
    };

    const addCustomInterest = () => {
        if (customInterest.trim() && !selectedInterests.includes(customInterest.trim())) {
            onChange([...selectedInterests, customInterest.trim()]);
            setCustomInterest('');
        }
    };

    return (
        <div className="space-y-4">
            <Label className="text-base font-semibold">Disease Interests</Label>
            <p className="text-sm text-muted-foreground">Select areas of health you are interested in following.</p>

            <div className="flex flex-wrap gap-2 mb-4">
                {selectedInterests.map((interest) => isEditing ? (
                    <button
                        key={interest}
                        type="button"
                        aria-label={`Remove ${interest}`}
                        className={badgeVariants({ className: 'pl-3 pr-2 py-1 text-sm cursor-pointer hover:bg-destructive hover:text-destructive-foreground' })}
                        onClick={e => toggleFrom(e.currentTarget, interest)}
                    >
                        {interest}
                        <X size={14} className="ml-1" />
                    </button>
                ) : (
                    <Badge key={interest} className="pl-3 pr-2 py-1 text-sm">{interest}</Badge>
                ))}
            </div>

            {isEditing && (
                <div className="space-y-4 p-4 border rounded-lg bg-muted/30">
                    <div className="space-y-2">
                        <Label id="interest-list">Add from list</Label>
                        <div role="group" aria-labelledby="interest-list" className="flex flex-wrap gap-2">
                            {predefinedInterests.filter(i => !selectedInterests.includes(i)).map((interest) => (
                                <button
                                    key={interest}
                                    type="button"
                                    className={badgeVariants({ variant: 'outline', className: 'py-1 cursor-pointer hover:bg-primary hover:text-primary-foreground' })}
                                    onClick={e => toggleFrom(e.currentTarget, interest)}
                                >
                                    <Plus size={12} className="mr-1" />
                                    {interest}
                                </button>
                            ))}
                        </div>
                    </div>

                    <div className="flex items-end gap-2">
                        <div className="flex-1 space-y-2">
                            <Label htmlFor="custom-interest">Add custom interest</Label>
                            <Input
                                id="custom-interest"
                                placeholder="e.g. Rare Diseases"
                                value={customInterest}
                                onChange={(e) => setCustomInterest(e.target.value)}
                                onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addCustomInterest())}
                            />
                        </div>
                        <Button type="button" size="icon" aria-label="Add this interest" onClick={addCustomInterest} disabled={!customInterest.trim()}>
                            <Plus size={18} />
                        </Button>
                    </div>
                </div>
            )}
        </div>
    );
}
