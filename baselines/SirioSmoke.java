import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.oristool.models.gspn.GSPNTransient;
import org.oristool.models.pn.MarkingConditionStopCriterion;
import org.oristool.models.stpn.TransientSolution;
import org.oristool.models.stpn.trans.TreeTransient;
import org.oristool.models.stpn.trees.StochasticTransitionFeature;
import org.oristool.petrinet.Marking;
import org.oristool.petrinet.MarkingCondition;
import org.oristool.petrinet.PetriNet;
import org.oristool.petrinet.Place;
import org.oristool.petrinet.Transition;
import org.oristool.util.Pair;

/** Executes the preregistered EXP/UNIF persistent-timer interface probes. */
public final class SirioSmoke {
    private record Spec(String id, String normalRate, String faultRate, String density) { }

    private static final class Observation {
        double completed;
        double mass;
        int states;
    }

    private static List<Spec> readSpecs(Path input) throws Exception {
        List<Spec> specs = new ArrayList<>();
        try (BufferedReader reader = Files.newBufferedReader(input)) {
            String line = reader.readLine();
            while ((line = reader.readLine()) != null) {
                String[] fields = line.split("\\t", -1);
                if (fields.length != 4)
                    throw new IllegalArgumentException("invalid model TSV row");
                specs.add(new Spec(fields[0], fields[1], fields[2], fields[3]));
            }
        }
        return specs;
    }

    private static PetriNet build(Spec spec, Marking initial, List<Place> outputs) {
        PetriNet pn = new PetriNet();
        Place normalStart = pn.addPlace("normal_start");
        Place faultStart = pn.addPlace("fault_start");
        Place normalDone = pn.addPlace("normal_done");
        Place faultDone = pn.addPlace("fault_done");
        Place allDone = pn.addPlace("all_done");
        Transition normal = pn.addTransition("normal");
        Transition fault = pn.addTransition("fault");

        if (spec.density().equals("EXP")) {
            normal.addFeature(StochasticTransitionFeature.newExponentialInstance(spec.normalRate()));
            fault.addFeature(StochasticTransitionFeature.newExponentialInstance(spec.faultRate()));
        } else if (spec.density().equals("UNIF")) {
            BigDecimal normalUpper = new BigDecimal("2").divide(
                    new BigDecimal(spec.normalRate()), java.math.MathContext.DECIMAL128);
            BigDecimal faultUpper = new BigDecimal("2").divide(
                    new BigDecimal(spec.faultRate()), java.math.MathContext.DECIMAL128);
            normal.addFeature(StochasticTransitionFeature.newUniformInstance(BigDecimal.ZERO, normalUpper));
            fault.addFeature(StochasticTransitionFeature.newUniformInstance(BigDecimal.ZERO, faultUpper));
        } else {
            throw new IllegalArgumentException("unknown density");
        }

        pn.addPrecondition(normalStart, normal);
        pn.addPrecondition(faultStart, fault);
        pn.addPostcondition(normal, normalDone);
        pn.addPostcondition(normal, allDone);
        pn.addPostcondition(fault, faultDone);
        pn.addPostcondition(fault, allDone);
        initial.addTokens(normalStart, 1);
        initial.addTokens(faultStart, 1);
        outputs.add(allDone);
        return pn;
    }

    private static Observation exponential(PetriNet pn, Marking initial, Place allDone) {
        GSPNTransient analysis = GSPNTransient.builder()
                .timePoints(new double[] {1.0})
                .error(1e-10)
                .stopOn(MarkingCondition.fromString("all_done > 1"))
                .build();
        if (!analysis.canAnalyze(pn))
            throw new IllegalArgumentException("GSPNTransient rejected EXP model");
        Pair<Map<Marking, Integer>, double[][]> result = analysis.compute(pn, initial);
        double completed = 0.0;
        double mass = 0.0;
        for (Map.Entry<Marking, Integer> entry : result.first().entrySet()) {
            double value = result.second()[0][entry.getValue()];
            mass += value;
            if (entry.getKey().getTokens(allDone) >= 2)
                completed += value;
        }
        Observation observation = new Observation();
        observation.completed = completed;
        observation.mass = mass;
        observation.states = result.first().size();
        return observation;
    }

    private static Observation uniform(PetriNet pn, Marking initial, Place allDone) {
        TreeTransient analysis = TreeTransient.builder()
                .timeBound(BigDecimal.ONE)
                .timeStep(new BigDecimal("0.25"))
                .stopOn(() -> new MarkingConditionStopCriterion("all_done > 1"))
                .build();
        if (!analysis.canAnalyze(pn))
            throw new IllegalArgumentException("TreeTransient rejected UNIF model");
        TransientSolution<Marking, Marking> result = analysis.compute(pn, initial);
        int last = result.getSolution().length - 1;
        double completed = 0.0;
        double mass = 0.0;
        List<Marking> states = result.getColumnStates();
        for (int i = 0; i < states.size(); i++) {
            double value = result.getSolution()[last][0][i];
            mass += value;
            if (states.get(i).getTokens(allDone) >= 2)
                completed += value;
        }
        Observation observation = new Observation();
        observation.completed = completed;
        observation.mass = mass;
        observation.states = states.size();
        return observation;
    }

    private static String csv(String value) {
        return "\"" + value.replace("\"", "\"\"").replace("\n", " ").replace("\r", " ") + "\"";
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 2)
            throw new IllegalArgumentException("usage: SirioSmoke models.tsv output.csv");
        List<Spec> specs = readSpecs(Path.of(args[0]));
        try (BufferedWriter writer = Files.newBufferedWriter(Path.of(args[1]))) {
            writer.write("model_id,density,result_status,observed_probability,probability_mass,state_count,completion_condition,persistent_enabling,error_detail\n");
            for (Spec spec : specs) {
                String status = "EXHAUSTED_FOR_MODEL";
                String observed = "";
                String mass = "";
                String states = "";
                String persistent = "";
                String error = "";
                try {
                    Marking initial = new Marking();
                    List<Place> outputs = new ArrayList<>();
                    PetriNet pn = build(spec, initial, outputs);
                    Observation result = spec.density().equals("EXP")
                            ? exponential(pn, initial, outputs.get(0))
                            : uniform(pn, initial, outputs.get(0));
                    observed = Double.toString(result.completed);
                    mass = Double.toString(result.mass);
                    states = Integer.toString(result.states);
                    persistent = "PASS";
                } catch (IllegalArgumentException exc) {
                    status = "UNSUPPORTED";
                    persistent = "NOT_MEASURED";
                    error = exc.getClass().getName() + ": " + String.valueOf(exc.getMessage());
                } catch (Exception exc) {
                    status = "FAILED";
                    persistent = "NOT_MEASURED";
                    error = exc.getClass().getName() + ": " + String.valueOf(exc.getMessage());
                }
                writer.write(String.join(",",
                        csv(spec.id()), csv(spec.density()), csv(status), csv(observed), csv(mass),
                        csv(states), csv("all_done > 1"), csv(persistent), csv(error)) + "\n");
                System.out.println(spec.id() + " " + spec.density() + " " + status + " " + observed);
            }
        }
    }
}
