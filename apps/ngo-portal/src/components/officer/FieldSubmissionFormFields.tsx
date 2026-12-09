'use client';

import React from 'react';
import type { NeedCategory, NeedUrgency } from '@unitecare/api-client';

export interface FieldSubmissionFormValues {
  title: string;
  description: string;
  branch_id: string;
  locality: string;
  pin_code: string;
  ward_or_gp: string;
  landmark: string;
  city: string;
  district: string;
  state_province: string;
  address_line: string;
  urgency: NeedUrgency;
  category: NeedCategory;
  affected_families_count: string;
  affected_people_count: string;
  source_of_information: string;
  additional_notes: string;
}

export interface FieldSubmissionFormFieldsProps {
  values: FieldSubmissionFormValues;
  onChange: (patch: Partial<FieldSubmissionFormValues>) => void;
  branchOptions?: Array<{ id: string; name: string }>;
  allowOrgHqBranch?: boolean;
  showExtendedFields?: boolean;
  prepopulatedFields?: Set<string>;
}

function FieldLabel({
  label,
  required,
  fromReporter,
}: {
  label: string;
  required?: boolean;
  fromReporter?: boolean;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-1 mb-1">
      <label className="block font-semibold text-slate-700">
        {label}
        {required ? ' *' : ''}
      </label>
      {fromReporter && (
        <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-indigo-50 border border-indigo-200 text-indigo-800 text-[10px] font-semibold">
          From Reporter
        </span>
      )}
    </div>
  );
}

/**
 * Canonical Field Submission form fields shared between manual field-submission intake
 * and Need Officer completion/refinement of accepted reporter submissions.
 */
export function FieldSubmissionFormFields({
  values,
  onChange,
  branchOptions,
  allowOrgHqBranch = false,
  showExtendedFields = true,
  prepopulatedFields,
}: FieldSubmissionFormFieldsProps) {
  const isFromReporter = (fieldKey: string) => Boolean(prepopulatedFields?.has(fieldKey));

  return (
    <div className="space-y-3.5 text-xs">
      <div>
        <FieldLabel label="Title" required fromReporter={isFromReporter('title')} />
        <input
          type="text"
          required
          aria-label="Title"
          value={values.title}
          onChange={(e) => onChange({ title: e.target.value })}
          placeholder="Short summary of ground report"
          className="w-full px-3 py-2 rounded-lg border border-slate-300"
        />
      </div>

      <div>
        <FieldLabel label="Description" required fromReporter={isFromReporter('description')} />
        <textarea
          required
          rows={3}
          aria-label="Description"
          value={values.description}
          onChange={(e) => onChange({ description: e.target.value })}
          placeholder="Detailed field observations and situation report..."
          className="w-full px-3 py-2 rounded-lg border border-slate-300"
        />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <FieldLabel label="Domain" required fromReporter={isFromReporter('category')} />
          <select
            aria-label="Domain"
            value={values.category}
            onChange={(e) => onChange({ category: e.target.value as NeedCategory })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
          >
            <option value="food_and_nutrition">Food &amp; Nutrition</option>
            <option value="healthcare">Healthcare &amp; Medical</option>
            <option value="disaster_relief">Disaster Relief</option>
            <option value="education">Education &amp; Schooling</option>
            <option value="shelter_and_wash">Shelter &amp; WASH</option>
            <option value="livelihood">Livelihood</option>
            <option value="other">Other</option>
          </select>
        </div>
        <div>
          <FieldLabel label="Urgency" required fromReporter={isFromReporter('urgency')} />
          <select
            aria-label="Urgency"
            value={values.urgency}
            onChange={(e) => onChange({ urgency: e.target.value as NeedUrgency })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
          >
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
        </div>
        {branchOptions && branchOptions.length > 0 && (
          <div>
            <FieldLabel label="Branch" />
            <select
              aria-label="Branch"
              value={values.branch_id}
              onChange={(e) => onChange({ branch_id: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
            >
              {allowOrgHqBranch && <option value="">Organization HQ</option>}
              {branchOptions.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <FieldLabel label="Locality" fromReporter={isFromReporter('locality')} />
          <input
            type="text"
            aria-label="Locality"
            value={values.locality}
            onChange={(e) => onChange({ locality: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300"
          />
        </div>
        <div>
          <FieldLabel label="City" required fromReporter={isFromReporter('city')} />
          <input
            type="text"
            required
            aria-label="City"
            value={values.city}
            onChange={(e) => onChange({ city: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300"
          />
        </div>
        <div>
          <FieldLabel label="State" required fromReporter={isFromReporter('state_province')} />
          <input
            type="text"
            required
            aria-label="State"
            value={values.state_province}
            onChange={(e) => onChange({ state_province: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300"
          />
        </div>
      </div>

      {showExtendedFields && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <FieldLabel label="PIN Code" fromReporter={isFromReporter('pin_code')} />
            <input
              type="text"
              aria-label="PIN Code"
              value={values.pin_code}
              onChange={(e) => onChange({ pin_code: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
          </div>
          <div>
            <FieldLabel label="Ward / GP" fromReporter={isFromReporter('ward_or_gp')} />
            <input
              type="text"
              aria-label="Ward / GP"
              value={values.ward_or_gp}
              onChange={(e) => onChange({ ward_or_gp: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
          </div>
          <div>
            <FieldLabel label="Landmark" fromReporter={isFromReporter('landmark')} />
            <input
              type="text"
              aria-label="Landmark"
              value={values.landmark}
              onChange={(e) => onChange({ landmark: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            />
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <FieldLabel label="District" fromReporter={isFromReporter('district')} />
          <input
            type="text"
            aria-label="District"
            value={values.district}
            onChange={(e) => onChange({ district: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300"
          />
        </div>
        <div>
          <FieldLabel label="Address (Private)" fromReporter={isFromReporter('address_line')} />
          <input
            type="text"
            aria-label="Address (Private)"
            value={values.address_line}
            onChange={(e) => onChange({ address_line: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div>
          <FieldLabel
            label="Affected Families"
            fromReporter={isFromReporter('affected_families_count')}
          />
          <input
            type="number"
            min={0}
            aria-label="Affected Families"
            value={values.affected_families_count}
            onChange={(e) => onChange({ affected_families_count: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300"
          />
        </div>
        <div>
          <FieldLabel
            label="Affected People"
            fromReporter={isFromReporter('affected_people_count')}
          />
          <input
            type="number"
            min={0}
            aria-label="Affected People"
            value={values.affected_people_count}
            onChange={(e) => onChange({ affected_people_count: e.target.value })}
            className="w-full px-3 py-2 rounded-lg border border-slate-300"
          />
        </div>
        <div>
          <FieldLabel
            label="Source of Info"
            fromReporter={isFromReporter('source_of_information')}
          />
          <input
            type="text"
            aria-label="Source of Info"
            value={values.source_of_information}
            onChange={(e) => onChange({ source_of_information: e.target.value })}
            placeholder="e.g. Ward visit"
            className="w-full px-3 py-2 rounded-lg border border-slate-300"
          />
        </div>
      </div>

      {showExtendedFields && (
        <div>
          <FieldLabel label="Additional Notes" fromReporter={isFromReporter('additional_notes')} />
          <textarea
            rows={2}
            aria-label="Additional Notes"
            value={values.additional_notes}
            onChange={(e) => onChange({ additional_notes: e.target.value })}
            placeholder="Field observations, access constraints, or follow-up notes..."
            className="w-full px-3 py-2 rounded-lg border border-slate-300"
          />
        </div>
      )}
    </div>
  );
}
