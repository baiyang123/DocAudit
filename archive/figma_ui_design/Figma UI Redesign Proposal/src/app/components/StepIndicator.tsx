import { Check } from 'lucide-react';
import type { CurrentStep } from '../App';

interface StepIndicatorProps {
  currentStep: CurrentStep;
}

const steps = [
  { number: 1, label: '选择审核方式' },
  { number: 2, label: '上传与审核' },
  { number: 3, label: '查看结果' },
];

export function StepIndicator({ currentStep }: StepIndicatorProps) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-8">
      <div className="flex items-center justify-between max-w-3xl mx-auto">
        {steps.map((step, index) => (
          <div key={step.number} className="flex items-center flex-1">
            <div className="flex flex-col items-center flex-1">
              <div
                className={`
                  w-12 h-12 rounded-full flex items-center justify-center font-semibold text-sm transition-all
                  ${
                    currentStep > step.number
                      ? 'bg-blue-600 text-white shadow-lg shadow-blue-600/30'
                      : currentStep === step.number
                      ? 'bg-blue-600 text-white shadow-lg shadow-blue-600/30 ring-4 ring-blue-100'
                      : 'bg-slate-100 text-slate-400'
                  }
                `}
              >
                {currentStep > step.number ? (
                  <Check className="w-6 h-6" />
                ) : (
                  step.number
                )}
              </div>
              <div className="mt-3 text-center">
                <div
                  className={`
                    text-sm font-medium transition-colors
                    ${currentStep >= step.number ? 'text-slate-900' : 'text-slate-400'}
                  `}
                >
                  {step.label}
                </div>
              </div>
            </div>
            
            {index < steps.length - 1 && (
              <div
                className={`
                  h-0.5 flex-1 mx-4 transition-colors
                  ${currentStep > step.number ? 'bg-blue-600' : 'bg-slate-200'}
                `}
              />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
