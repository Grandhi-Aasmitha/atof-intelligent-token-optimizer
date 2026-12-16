package dev.atof;

import com.google.gson.JsonObject;
import java.util.Locale;

/** Conservative summary of retained per-client activity; no model or billing claims. */
final class ActivitySummary {
    private ActivitySummary(){}
    static String metrics(JsonObject data){
        JsonObject candidate=object(data,"latest_candidate"),outcome=object(data,"latest_outcome");
        if(candidate==null)return "Estimates: unavailable · timestamp: unavailable · delivery: unavailable · fidelity: unavailable";
        String delivery=text(candidate,"delivery_stage");if(delivery.isBlank())delivery=text(outcome,"event");
        String fidelity="candidate_returned".equals(text(outcome,"event"))?"backend candidate gate accepted":"unavailable";
        return "Estimates: "+number(candidate,"before_estimate")+" → "+number(candidate,"after_estimate")+
                " tokens; "+number(candidate,"saved_estimate")+" removed ("+number(candidate,"reduction_pct")+
                ") · timestamp: "+value(text(candidate,"timestamp"))+" · delivery: "+value(delivery)+" · fidelity: "+fidelity;
    }
    private static JsonObject object(JsonObject parent,String key){return parent!=null&&parent.has(key)&&parent.get(key).isJsonObject()?parent.getAsJsonObject(key):null;}
    private static String text(JsonObject parent,String key){try{return parent!=null&&parent.has(key)&&!parent.get(key).isJsonNull()?parent.get(key).getAsString():"";}catch(Exception e){return "";}}
    private static String value(String text){return text.isBlank()?"unavailable":text;}
    private static String number(JsonObject data,String key){
        try{var v=data.get(key);if(v==null||v.isJsonNull()||!v.isJsonPrimitive()||!v.getAsJsonPrimitive().isNumber())return "unavailable";
            double n=v.getAsDouble();return !Double.isFinite(n)||n<0?"unavailable":key.equals("reduction_pct")?String.format(Locale.US,"%.1f%%",n):String.format(Locale.US,"%,.0f",n);
        }catch(Exception e){return "unavailable";}
    }
}
