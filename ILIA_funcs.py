import statistics as st
import numpy as np
from scipy import signal
from astropy.timeseries import LombScargle

# Define user functions
def fit_func1(x, a, b):
    return a * x + b

def fit_func2(x, a, b, c):
    return a*np.power(x,2) + b*x + c

def fit_func3(x, a, b, c, d):
    return a*np.power(x,3) + b*np.power(x,2) + c*x + d

def fit_func4(x, a0, a1, a2, a3, a4):
    return a4*np.power(x,4) + a3*np.power(x,3) + a2*np.power(x,2) + a1*x + a0

def fit_func_sin(x,a1,b1,c1,a2,b2,c2,d):
    return a1*np.sin(b1*x+c1)+a2*np.cos(b2*x+c2)+d

def get_power_spec(t, f, sl=1, nterms=1, m_f=10):

    # sl - confidence level scaling factor
    # num_f - 
    freq = np.linspace(0.01, m_f, 50000)
    ls = LombScargle(t, f, nterms=nterms)    
    power = ls.power(freq, method='chi2')
    
    if nterms > 1:
        conf_lev = 0.
    else:
        conf_lev = ls.false_alarm_level(0.5) 

    peak_i, peak_v = signal.find_peaks(power, height=conf_lev*sl)
    peaks = peak_v['peak_heights']

    peaks1 = np.stack((peak_i, peaks), axis=1)
    peaks2 = peaks1[(-peaks1[:,1]).argsort()]

    print('##', 'Freq.', 'Period.', 'Power')
    for i_n in range(len(peaks2)):
        max_p = peaks2.item((i_n,1))
        max_p_index = int(peaks2.item((i_n,0)))
        max_f = freq[max_p_index]
        peaks2[i_n,0] = max_f
        
        if nterms > 1:
            print(i_n+1, max_f.round(4), round(1/max_f,4), round(max_p, 4))
        else:
            print(i_n+1, max_f.round(4), round(1/max_f,4), round(max_p, 4))
    
    mean_flux = float(st.mean(f))
    stdev_flux = float(np.std(f))
    return ls, freq, power, conf_lev, peaks2, mean_flux, stdev_flux